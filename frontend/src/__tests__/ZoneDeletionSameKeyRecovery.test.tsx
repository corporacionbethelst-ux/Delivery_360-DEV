import { importZoneDeletionRecovery, ZONE_DELETION_IMPORTED, readPendingZoneDeletion, rememberZoneDeletion } from "@/lib/zone-deletion-journal";
import { useState } from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import {
  useZoneMutation,
  ZoneMutationDialog,
} from "@/components/zones/ZoneMutationDialog";
import { zoneService } from "@/services/zone.service";
import { clearStoredTokens, storeTokens } from "@/lib/auth-session";
import { toast } from "@/lib/feedback";
let mockRole = "GERENTE",
  mockAuthenticated = true,
  mockUser = "11111111-1111-4111-8111-111111111111";
const mockRouter = { push: jest.fn() };
jest.mock("next/navigation", () => ({ useRouter: () => mockRouter }));
jest.mock("@/stores/authStore", () => ({
  useAuthStore: () => ({
    isAuthenticated: mockAuthenticated,
    user: { id: mockUser, role: mockRole },
  }),
}));
jest.mock("@/services/zone.service", () => ({
  zoneService: {
    update: jest.fn(),
    delete: jest.fn(),
    deleteWithReceipt: jest.fn(),
    getDeletionReceipt: jest.fn(),
    getById: jest.fn(),
  },
}));
jest.mock("@/lib/feedback", () => ({ toast: { success: jest.fn() } }));
const id = "123e4567-e89b-42d3-a456-426614174000",
  other = "123e4567-e89b-42d3-a456-426614174001";
const requestKey = "11111111-1111-4111-8111-111111111120";
function deletion(
  result = {
    id,
    message: "Zona eliminada exitosamente" as const,
    metadata_revision: "a".repeat(64),
  },
) {
  return {
    version: 1 as const,
    actor_id: mockUser,
    request_key: requestKey,
    zone_id: id,
    metadata_revision: result.metadata_revision,
    created_at: "2026-12-21T00:00:00Z",
    result,
  };
}
const payload = {
  name: "Centro nuevo",
  code: "AB CD",
  description: null,
  estimated_time_min: 30,
  is_active: true,
  is_priority: false,
  color_hex: "#a855f7",
  center_lat: 0,
  center_lng: null,
};
const row = { metadata_revision: "a".repeat(64), id, ...payload };
const target = {
  metadata_revision: "a".repeat(64),
  id,
  name: "Centro cargado",
};
const service = jest.mocked(zoneService),
  onRecord = jest.fn(),
  onRetire = jest.fn(),
  onRefresh = jest.fn();
function Shell({
  catalog = false,
  missingRevision = false,
}: {
  catalog?: boolean;
  missingRevision?: boolean;
}) {
  const [selected, setSelected] = useState({
    ...target,
    metadata_revision: missingRevision ? undefined : target.metadata_revision,
  });
  const c = useZoneMutation({
    onRecord: (record) => {
      onRecord(record);
      setSelected({
        id: record.id,
        name: record.name,
        metadata_revision: record.metadata_revision,
      });
    },
    onRetire,
    ...(catalog ? { onRefresh } : {}),
  });
  return (
    <>
      <button disabled={c.busy} onClick={() => c.save(selected, payload)}>
        Guardar prueba
      </button>
      <button disabled={c.busy} onClick={() => c.beginDelete(selected)}>
        Eliminar prueba
      </button>
      <button onClick={() => c.changeOpen(true)}>Reabrir prueba</button>
      <button data-testid="prepare-contract" onClick={c.prepareRetry}>Preparar por contrato</button>
      <button data-testid="confirm-contract" onClick={() => void c.confirmRetry()}>Confirmar por contrato</button>
      <output data-testid="phase">{c.operation?.phase ?? "idle"}</output>
      <ZoneMutationDialog control={c} />
    </>
  );
}
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}
function start(kind: "update" | "delete") {
  fireEvent.click(
    screen.getByRole("button", {
      name: kind === "update" ? "Guardar prueba" : "Eliminar prueba",
    }),
  );
  if (kind === "delete")
    fireEvent.click(screen.getByRole("button", { name: "Sí, eliminar zona" }));
}
beforeEach(() => {
  sessionStorage.clear();
  jest.clearAllMocks();
  Object.defineProperty(globalThis.crypto, "randomUUID", {
    configurable: true,
    writable: true,
    value: jest.fn(() => requestKey),
  });
  clearStoredTokens();
  storeTokens({ access_token: "synthetic198", refresh_token: "refresh198" });
  mockRole = "GERENTE";
  mockUser = "11111111-1111-4111-8111-111111111111";
  mockAuthenticated = true;
  service.update.mockResolvedValue(row as never);
  service.deleteWithReceipt.mockResolvedValue(deletion());
  service.getDeletionReceipt.mockResolvedValue(deletion());
  service.getById.mockResolvedValue(row as never);
  onRefresh.mockResolvedValue(true);
});
afterEach(() => clearStoredTokens());

const actor = "11111111-1111-4111-8111-111111111111";
const record = () => ({version:1 as const,actorId:actor,zoneId:id,requestKey,metadataRevision:"a".repeat(64)});
const click = (name:string) => fireEvent.click(screen.getByRole("button",{name}));
async function uncertain() {
  service.deleteWithReceipt.mockRejectedValueOnce(Error("lost acknowledgement"));
  const view=render(<Shell/>);start("delete");
  await screen.findByText("No se pudo confirmar el resultado. El envío permanece bloqueado; consulta la ficha sin repetir la operación.");
  return view;
}
async function missing() {
  const view=await uncertain();
  service.getDeletionReceipt.mockRejectedValueOnce({status:404});click("Consultar comprobante");
  await screen.findByText(/La solicitud podría seguir en curso/);return view;
}
function prepare(){click("Revisar reenvío con la misma clave");}
function confirm(){click("Sí, reenviar con la misma clave");}
it.each(["GERENTE","SUPERADMIN"])("requires two explicit steps and preserves the original identity for %s",async role=>{
 mockRole=role;await missing();expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);prepare();
 expect(screen.getByRole("heading",{name:"Confirmar reenvío de solicitud"})).toBeInTheDocument();expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);
 confirm();await screen.findByText("El comprobante confirma la eliminación de esta zona.");expect(service.deleteWithReceipt.mock.calls).toEqual([[id,"a".repeat(64),requestKey,actor],[id,"a".repeat(64),requestKey,actor]]);expect(crypto.randomUUID).toHaveBeenCalledTimes(1);expect(readPendingZoneDeletion(actor)).toBeNull();expect(service.getDeletionReceipt).toHaveBeenCalledTimes(1);
});
it("cannot prepare or confirm before a missing-receipt lookup",async()=>{await uncertain();fireEvent.click(screen.getByTestId("prepare-contract"));fireEvent.click(screen.getByTestId("confirm-contract"));expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);expect(screen.queryByText("Sí, reenviar con la misma clave")).toBeNull();});
it("does not resend an already confirmed receipt",async()=>{await uncertain();click("Consultar comprobante");await screen.findByText("El comprobante confirma la eliminación de esta zona.");fireEvent.click(screen.getByTestId("prepare-contract"));fireEvent.click(screen.getByTestId("confirm-contract"));expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);});
it("requires confirmation after preparing",async()=>{await missing();fireEvent.click(screen.getByTestId("confirm-contract"));expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);});
it.each([400,409,500,"foreign","malformed"])("does not enable replay after another lookup outcome: %s",async failure=>{
 await uncertain();if(typeof failure==="number")service.getDeletionReceipt.mockRejectedValueOnce({status:failure});else service.getDeletionReceipt.mockResolvedValueOnce((failure==="foreign"?{...deletion(),request_key:other}:{version:1}) as never);click("Consultar comprobante");await screen.findByText(/No se pudo confirmar el comprobante/);fireEvent.click(screen.getByTestId("prepare-contract"));fireEvent.click(screen.getByTestId("confirm-contract"));expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);expect(readPendingZoneDeletion(actor)).toEqual(record());
});
it.each([401,403])("retires private data and keeps the journal after lookup denial %s",async status=>{await uncertain();service.getDeletionReceipt.mockRejectedValueOnce({status});click("Consultar comprobante");await screen.findByText(/El acceso no permite continuar/);expect(screen.queryByLabelText("Clave del comprobante")).toBeNull();expect(readPendingZoneDeletion(actor)).toEqual(record());});
it("cancels a review without another POST or journal clearing",async()=>{await missing();prepare();click("Cancelar reenvío");click("Reabrir prueba");expect(screen.queryByText("Sí, reenviar con la misma clave")).toBeNull();expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);expect(readPendingZoneDeletion(actor)).toEqual(record());});
it.each([400,409,422,428,500,"lost"])("keeps the pending identity after an unconfirmed retry: %s",async status=>{await missing();service.deleteWithReceipt.mockRejectedValueOnce(typeof status==="number"?{status,message:"private detail"}:Error("private transport"));prepare();confirm();await screen.findByText(/No se pudo confirmar el reenvío/);expect(screen.queryByText("Revisar reenvío con la misma clave")).toBeNull();expect(readPendingZoneDeletion(actor)).toEqual(record());expect(service.deleteWithReceipt).toHaveBeenCalledTimes(2);expect(screen.queryByText(/private detail|private transport/)).toBeNull();});
it.each(["actor","key","zone","revision"])("rejects a contradictory retry receipt: %s",async field=>{await missing();const receipt=deletion();const bad={...receipt,...(field==="actor"?{actor_id:other}:field==="key"?{request_key:other}:field==="zone"?{zone_id:other}:{metadata_revision:"b".repeat(64)})};service.deleteWithReceipt.mockResolvedValueOnce(bad as never);prepare();confirm();await screen.findByText(/No se pudo confirmar el reenvío/);expect(readPendingZoneDeletion(actor)).toEqual(record());expect(screen.queryByText("Resultado confirmado")).toBeNull();});
it.each([401,403])("keeps the journal after retry authorization denial %s",async status=>{await missing();service.deleteWithReceipt.mockRejectedValueOnce({status});prepare();confirm();await screen.findByText(/El acceso no permite continuar/);expect(readPendingZoneDeletion(actor)).toEqual(record());expect(screen.queryByLabelText("Clave del comprobante")).toBeNull();});
it("reserves one retry for a same-tick double click",async()=>{await missing();const result=deferred<ReturnType<typeof deletion>>();service.deleteWithReceipt.mockReturnValueOnce(result.promise);prepare();const b=screen.getByRole("button",{name:"Sí, reenviar con la misma clave"});act(()=>{b.click();b.click()});expect(service.deleteWithReceipt).toHaveBeenCalledTimes(2);await act(async()=>result.resolve(deletion()));expect(readPendingZoneDeletion(actor)).toBeNull();});
it.each(["missing","corrupt","key","zone","revision"])("does not resend if the journal changed after review: %s",async mode=>{await missing();prepare();const key="delivery360:pending-zone-deletion:v1:"+actor;if(mode==="missing")sessionStorage.removeItem(key);else sessionStorage.setItem(key,mode==="corrupt"?"{bad":JSON.stringify({...record(),...(mode==="key"?{requestKey:other}:mode==="zone"?{zoneId:other}:{metadataRevision:"b".repeat(64)})}));const saved=sessionStorage.getItem(key);confirm();await screen.findByText(/El registro pendiente no permite/);expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);expect(sessionStorage.getItem(key)).toBe(saved);});
it("checks the journal before offering a review",async()=>{await missing();sessionStorage.removeItem("delivery360:pending-zone-deletion:v1:"+actor);prepare();await screen.findByText(/El registro pendiente no permite/);expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);});
it.each(["account","role","credentials","unmount"])("discards a delayed retry response after %s changes",async change=>{const view=await missing();const result=deferred<ReturnType<typeof deletion>>();service.deleteWithReceipt.mockReturnValueOnce(result.promise);const ack=deletion();prepare();confirm();if(change==="account")mockUser=other;if(change==="role")mockRole="OPERADOR";if(change==="credentials")act(()=>storeTokens({access_token:"new206",refresh_token:"new-refresh206"}));if(change==="unmount")view.unmount();else view.rerender(<Shell/>);await act(async()=>result.resolve(ack));expect(readPendingZoneDeletion(actor)).toEqual(record());expect(screen.queryByText("El comprobante confirma la eliminación de esta zona.")).toBeNull();});
it("recovers the same identity after a new component mounts",async()=>{rememberZoneDeletion(record());render(<Shell/>);await screen.findByText(/Se recuperó una solicitud pendiente/);expect(service.deleteWithReceipt).not.toHaveBeenCalled();service.getDeletionReceipt.mockRejectedValueOnce({status:404});click("Consultar comprobante");await screen.findByText(/La solicitud podría seguir en curso/);prepare();confirm();await screen.findByText("El comprobante confirma la eliminación de esta zona.");expect(service.deleteWithReceipt).toHaveBeenCalledWith(id,"a".repeat(64),requestKey,actor);expect(crypto.randomUUID).not.toHaveBeenCalled();});
it.each(["OPERADOR","CLIENTE","AUDITOR"])("cannot force replay for %s",role=>{mockRole=role;render(<Shell/>);fireEvent.click(screen.getByTestId("prepare-contract"));fireEvent.click(screen.getByTestId("confirm-contract"));expect(service.deleteWithReceipt).not.toHaveBeenCalled();});
it("does not enable deletion replay from a metadata update failure",async()=>{service.update.mockRejectedValueOnce(Error("lost"));render(<Shell/>);start("update");await screen.findByText(/No se pudo confirmar el resultado/);service.getById.mockRejectedValueOnce({status:404});click("Consultar ficha actual");await screen.findByText(/Esto no atribuye su eliminación/);fireEvent.click(screen.getByTestId("prepare-contract"));fireEvent.click(screen.getByTestId("confirm-contract"));expect(service.deleteWithReceipt).not.toHaveBeenCalled();});

it("does not remove a newer journal when an earlier retry is confirmed",async()=>{await missing();const result=deferred<ReturnType<typeof deletion>>();service.deleteWithReceipt.mockReturnValueOnce(result.promise);prepare();confirm();const newer={...record(),requestKey:other};sessionStorage.setItem("delivery360:pending-zone-deletion:v1:"+actor,JSON.stringify(newer));await act(async()=>result.resolve(deletion()));await screen.findByText("El comprobante confirma la eliminación de esta zona.");expect(readPendingZoneDeletion(actor)).toEqual(newer);});
it("fails privately when the journal becomes unreadable before the retry",async()=>{await missing();prepare();const get=Storage.prototype.getItem;const spy=jest.spyOn(Storage.prototype,"getItem").mockImplementation(function(this:Storage,k:string){if(k.startsWith("delivery360:pending-zone-deletion:"))throw Error("private storage");return get.call(this,k)});try{confirm();await screen.findByText(/El registro pendiente no permite/);expect(service.deleteWithReceipt).toHaveBeenCalledTimes(1);expect(screen.queryByText(/private storage/)).toBeNull();}finally{spy.mockRestore();}expect(readPendingZoneDeletion(actor)).toEqual(record());});
