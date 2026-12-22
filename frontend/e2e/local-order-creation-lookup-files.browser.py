"""Preserve an uncertain creation key, reopen a fresh real session and explicitly read its receipt."""
import argparse, hashlib, json, sys, time
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import local_test
from scripts.recovery import Recovery
from scripts.local_read_benchmark import OPERATIONAL_TABLES, verify_target
from playwright.sync_api import sync_playwright, expect

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--chromium",default="/usr/bin/chromium");p.add_argument("--artifacts-dir",type=Path,required=True);p.add_argument("--pricing-results",type=Path,required=True);p.add_argument("--wait-request-window",action="store_true");a=p.parse_args()
    tool=Recovery();verify_target(tool)
    if a.wait_request_window:
        for _ in range(61):time.sleep(1)
    a.artifacts_dir.mkdir(parents=True,exist_ok=True)
    fixture=json.loads(a.pricing_results.read_text());receipt=fixture["creation_receipt"];actor,key,oid=receipt["actor_id"],fixture["request_key"],fixture["order_id"]
    for v in (actor,key,oid):assert str(UUID(v))==v
    assert receipt["request_key"]==key and receipt["order_id"]==oid and receipt["pricing"]["total"]=="0.50"
    assert tool.source_sql(f"SELECT count(*) FROM order_creation_receipts WHERE actor_id='{actor}'::uuid AND request_key='{key}'::uuid AND order_id='{oid}'::uuid")=="1"
    tables=OPERATIONAL_TABLES|{"audit_logs"};before=tool.source_tables();assert tables<=before.keys();before={t:before[t] for t in sorted(tables)}
    accounts=json.loads(local_test.ACCOUNTS.read_text());base="http://localhost:"+str(tool.source["web_port"]);api="http://localhost:"+str(tool.source["api_port"])+"/api/v1"
    slot="delivery360-order-creation-review-v1:"+actor;raw=json.dumps(dict(version=2,owner=actor,request_key=key));reference=dict(format="delivery360.order-creation-lookup",version=1,actor_id=actor,request_key=key)
    checks,errors,rejected,writes,requests,downloads,screens=[],[],[],[],[],[],[]
    def passed(s):checks.append(s);print("passed:",s,flush=True)
    passed("marked laboratory and original actor-owned creation fixture verified")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,args=["--no-sandbox","--disable-dev-shm-usage"])
        def login(role,width=390):
            c=browser.new_context(viewport=dict(width=width,height=844),locale="es-VE",timezone_id="America/Caracas",reduced_motion="reduce",service_workers="block",accept_downloads=True);c.set_default_timeout(20000)
            account=accounts[role];r=c.request.post(api+"/auth/login",form=dict(username=account["email"],password=account["password"]),max_redirects=0);assert r.status==200;pair=r.json();headers={"Authorization":"Bearer "+pair["access_token"]}
            me=c.request.get(api+"/auth/me",headers=headers,max_redirects=0);assert me.status==200 and me.json()["role"]==role
            c.add_cookies([dict(name="auth-token",value=pair["access_token"],url=base)])
            c.add_init_script("localStorage.setItem('app_version','1.2.1');localStorage.setItem('access_token',"+json.dumps(pair["access_token"])+");localStorage.setItem('refresh_token',"+json.dumps(pair["refresh_token"])+");")
            def guard(route):
                q=route.request;u=urlparse(q.url);path=u.path.rstrip("/")
                if u.hostname not in ("localhost","127.0.0.1") or u.port not in (tool.source["web_port"],tool.source["api_port"]):rejected.append("external");route.abort();return
                if path.startswith("/api/v1/") and q.method not in ("GET","OPTIONS") and path not in ("/api/v1/auth/login","/api/v1/auth/refresh","/api/v1/auth/logout","/api/v1/notifications/read","/api/v1/notifications/read-all"):writes.append(dict(method=q.method,path=path));route.abort();return
                route.continue_()
            c.route("**/*",guard);page=c.new_page();page.on("pageerror",lambda e:errors.append(str(e)));page.on("request",lambda q:requests.append(dict(method=q.method,path=urlparse(q.url).path)) if urlparse(q.url).path.startswith("/api/v1/orders/creation-requests/") else None)
            return c,page,headers,me.json()["id"]
        for width in (320,390):
            c,page,headers,owner=login("SUPERADMIN",width);assert owner==actor
            if width==320:
                current=c.request.get(api+"/orders/"+oid,headers=headers,max_redirects=0);assert current.status==200 and current.json()["pricing"]["total"]=="0.70"
            page.goto(base+"/manager/operations/orders/new",wait_until="domcontentloaded");page.evaluate("v=>sessionStorage.setItem(v[0],v[1])",[slot,raw]);page.reload(wait_until="domcontentloaded")
            start=len(requests)
            with page.expect_download() as event:page.get_by_role("button",name="Guardar clave para consultar",exact=True).click()
            item=event.value;assert item.failure() is None and item.suggested_filename==f"delivery360-clave-creacion-{key}.json";target=a.artifacts_dir/f"lookup-key-{width}.json";item.save_as(target);data=target.read_bytes();assert json.loads(data)==reference
            assert len(requests)==start and page.evaluate("k=>sessionStorage.getItem(k)",slot)==raw
            downloads.append(dict(width=width,file=target.name,filename=item.suggested_filename,sha256=hashlib.sha256(data).hexdigest()))
            file=f"lookup-file-pending-{width}.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file);passed(f"{width}: uncertain reminder exports only its original account and key without HTTP or storage changes")
            c.close();c,page,_,owner=login("SUPERADMIN",width);assert owner==actor
            page.goto(base+"/manager/operations/orders/new",wait_until="domcontentloaded");assert page.evaluate("k=>sessionStorage.getItem(k)",slot) is None
            page.get_by_role("button",name="Buscar creación por clave",exact=True).click();outer=page.get_by_role("dialog",name="Consultar creación de orden",exact=True)
            outer.get_by_role("button",name="Cargar archivo de clave",exact=True).click();d=page.get_by_role("dialog",name="Usar archivo de clave",exact=True);d.get_by_label("Archivo de clave de creación",exact=True).set_input_files(target)
            expect(d.get_by_role("status",name="Clave de archivo leída")).to_contain_text(key);assert len(requests)==start
            d.get_by_role("button",name="Usar clave para consultar",exact=True).click();expect(outer.get_by_label("Clave de creación a consultar",exact=True)).to_have_value(key)
            assert len(requests)==start and page.evaluate("k=>sessionStorage.getItem(k)",slot) is None
            with page.expect_response(lambda r:r.request.method=="GET" and urlparse(r.url).path=="/api/v1/orders/creation-requests/"+key) as response:outer.get_by_role("button",name="Consultar creación",exact=True).click()
            assert response.value.status==200 and response.value.json()==receipt and len(requests)==start+1
            result=outer.get_by_role("status",name="Creación original verificada");expect(result).to_contain_text("USD 0,50");expect(result).not_to_contain_text("USD 0,70");result.get_by_text("USD 0,50",exact=True).scroll_into_view_if_needed()
            assert page.evaluate("k=>sessionStorage.getItem(k)",slot) is None and page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            file=f"lookup-file-reopened-{width}.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file);passed(f"{width}: a fresh session imports only the key and explicitly reads the original receipt without creating a local reminder");c.close()
        c,page,_,foreign=login("GERENTE");assert foreign!=actor
        page.goto(base+"/manager/operations/orders/new",wait_until="domcontentloaded");page.get_by_role("button",name="Buscar creación por clave",exact=True).click();page.get_by_role("dialog",name="Consultar creación de orden",exact=True).get_by_role("button",name="Cargar archivo de clave",exact=True).click()
        d=page.get_by_role("dialog",name="Usar archivo de clave",exact=True);start=len(requests);d.get_by_label("Archivo de clave de creación",exact=True).set_input_files(a.artifacts_dir/"lookup-key-320.json");expect(d.get_by_role("alert")).to_contain_text("no verificable para esta cuenta");expect(d.get_by_role("button",name="Usar clave para consultar",exact=True)).to_be_disabled();assert len(requests)==start
        file="lookup-file-foreign-390.png";page.screenshot(path=str(a.artifacts_dir/file),animations="disabled");screens.append(file);passed("a different account cannot apply the owner's file and makes no receipt request");c.close();browser.close()
    after=tool.source_tables();assert all(after[t]==v for t,v in before.items());assert not errors and not rejected and not writes and len(requests)==2 and all(q["method"]=="GET" for q in requests)
    passed("all protected original table hashes remain unchanged with zero business writes")
    (a.artifacts_dir/"results.json").write_text(json.dumps(dict(checks=checks,screenshots=screens,downloads=downloads,observed_creation_requests=requests,page_errors=errors,rejected_writes=rejected,business_writes=writes,receipt_actor_id=actor,request_key=key,order_id=oid,original_total="0.50",current_total="0.70",fresh_session_without_marker=True,import_never_reserves_or_queries=True,original_snapshot_before=before,original_snapshot_after={t:after[t] for t in before},protected_table_count=len(before),real_api=True),indent=2)+"\n")

if __name__=="__main__":main()
