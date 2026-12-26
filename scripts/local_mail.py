"""Opt-in private Mailpit mailbox for the marked local lab; authenticated verified TLS."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

if __package__:
    from . import local_test, ci_test_dependencies
    from .local_mail_material import SCRIPT
else:
    import local_test
    import ci_test_dependencies
    from local_mail_material import SCRIPT

IMAGE = "axllent/mailpit:v1.35.1@sha256:1f1a10999bb1ff72519f4d2693b1e08d878dd90f3beeb6abb5ecf1889f960721"
# Copy only the static executable; no unused Alpine shell/package runtime layers.
RUNTIME_RECIPE = (
    "FROM " + IMAGE + " AS upstream\n"
    "FROM scratch\n"
    "COPY --from=upstream /mailpit /mailpit\n"
    "WORKDIR /data\n"
    'ENTRYPOINT ["/mailpit"]\n'
)
RECIPE_SHA256 = hashlib.sha256(RUNTIME_RECIPE.encode()).hexdigest()
RUNTIME_IMAGE = "delivery360-local-mail:297-" + RECIPE_SHA256[:16]
FILES = {"root-ca.pem", "smtp-cert.pem", "smtp-key.pem", "auth", "ca-bundle.pem"}
RESERVED = {22, 8000, 8001, 8002, 8080, 8081, 8082, 8083, 8085, 9222, 31460, 50002}


def state_dir():
    return local_test.STATE / "mail"


def require(ok):
    if not ok:
        raise ValueError(
            "Configuración de correo local no válida; detalle privado omitido"
        )


def private(path, raw, *, public=False):
    require(not path.exists() and not path.is_symlink())
    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o644 if public else 0o600,
    )
    if public:
        chmod = getattr(os, "fchmod", None)
        if callable(chmod):
            chmod(fd, 0o644)
        else:
            os.chmod(path, 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)


def save_config(c):
    root = state_dir()
    require(not (root / "config.json").is_symlink())
    with tempfile.NamedTemporaryFile(dir=root, prefix=".config-", delete=False) as f:
        f.write((json.dumps(c, indent=2) + "\n").encode())
        temp = Path(f.name)
    os.replace(temp, root / "config.json")


def load(data, *, assets=True):
    root = state_dir()
    f = root / "config.json"
    require(not root.is_symlink() and not f.is_symlink() and f.is_file())
    require(f.stat().st_size <= 16384)
    c = json.loads(f.read_text())
    require(
        type(c) is dict
        and c.get("version") == 1
        and c.get("instance") == data["instance"]
        and type(c.get("enabled")) is bool
    )
    require(
        type(c.get("port")) is int
        and 1024 <= c["port"] <= 65535
        and c["port"] not in RESERVED | {data["api_port"], data["web_port"]}
    )
    require(
        c.get("username") == "mail-" + data["instance"]
        and re.fullmatch("[A-Za-z0-9_-]{32,128}", c.get("password", "")) is not None
    )
    require(re.fullmatch("[0-9]+:[0-9]+", c.get("container_user", "")) is not None)
    require(
        type(c.get("sha256")) is dict and set(c["sha256"]) == FILES | {"compose.json"}
    )
    require(not (root / "data").is_symlink() and (root / "data").is_dir())
    if assets:
        for name, digest in c["sha256"].items():
            path = root / name
            require(
                not path.is_symlink()
                and path.is_file()
                and path.stat().st_size <= 2 * 1024 * 1024
            )
            require(hashlib.sha256(path.read_bytes()).hexdigest() == digest)
    return c


def overlay_path(data):
    root = state_dir()
    f = root / "config.json"
    if not f.exists() and not f.is_symlink():
        return None
    c = load(data, assets=False)
    if not c["enabled"]:
        return None
    load(data)
    return root / "compose.json"


def overlay(data, c, root):
    mount = lambda name: {
        "type": "bind",
        "source": str((root / name).resolve()),
        "target": "/run/local-mail/" + name,
        "read_only": True,
    }
    return {
        "services": {
            "test-mail": {
                "image": RUNTIME_IMAGE,
                "user": c["container_user"],
                "ports": ["127.0.0.1:" + str(c["port"]) + ":8025"],
                "networks": ["laboratory"],
                "read_only": True,
                "cap_drop": ["ALL"],
                "security_opt": ["no-new-privileges:true"],
                "tmpfs": ["/tmp:rw,noexec,nosuid,size=32m"],
                "environment": {
                    "MP_DATABASE": "/data/mailpit.db",
                    "MP_UI_AUTH_FILE": "/run/local-mail/auth",
                    "MP_SMTP_AUTH_FILE": "/run/local-mail/auth",
                    "MP_SMTP_TLS_CERT": "/run/local-mail/smtp-cert.pem",
                    "MP_SMTP_TLS_KEY": "/run/local-mail/smtp-key.pem",
                    "MP_SMTP_REQUIRE_STARTTLS": "true",
                    "MP_SMTP_AUTH_ALLOW_INSECURE": "false",
                    "MP_DISABLE_VERSION_CHECK": "true",
                },
                "volumes": [mount(n) for n in ["auth", "smtp-cert.pem", "smtp-key.pem"]]
                + [
                    {
                        "type": "bind",
                        "source": str((root / "data").resolve()),
                        "target": "/data",
                    }
                ],
                "healthcheck": {
                    "test": ["CMD", "/mailpit", "readyz"],
                    "interval": "2s",
                    "timeout": "3s",
                    "retries": 30,
                },
            },
            "api": {
                "environment": {
                    "EMAILS_ENABLED": "true",
                    "SMTP_HOST": "test-mail",
                    "SMTP_PORT": "1025",
                    "SMTP_TLS": "true",
                    "SMTP_SSL": "false",
                    "SMTP_USER": c["username"],
                    "SMTP_PASSWORD": c["password"],
                    "EMAIL_FROM": "noreply.local-test@example.com",
                    "SSL_CERT_FILE": "/run/local-mail/ca-bundle.pem",
                },
                "volumes": [mount("ca-bundle.pem")],
            },
        }
    }


def command(data, docker, *, force_overlay=False):
    result = local_test.compose(data, docker)
    path = str(state_dir() / "compose.json")
    if force_overlay and path not in result:
        result += ["-f", path]
    return result


def run(args, *, raw=None, timeout=180):
    # Docker/SMTP diagnostics can contain private configuration; never print them.
    r = subprocess.run(
        args,
        input=raw,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=local_test.compose_environment(),
        timeout=timeout,
        check=False,
    )
    require(r.returncode == 0)
    require(len(r.stdout) <= 2 * 1024 * 1024)
    return r.stdout


def target():
    if __package__:
        from .recovery import Recovery
        from .local_read_benchmark import verify_target
    else:
        from recovery import Recovery
        from local_read_benchmark import verify_target
    tool = Recovery()
    verify_target(tool)
    return tool.source, tool.docker


def initialize(data, docker, port=3099):
    root = state_dir()
    if (root / "config.json").exists() or (root / "config.json").is_symlink():
        return load(data)
    require(
        type(port) is int
        and 1024 <= port <= 65535
        and port not in RESERVED | {data["api_port"], data["web_port"]}
    )
    require(not root.exists() and not root.is_symlink())
    root.mkdir(mode=0o700)
    (root / "data").mkdir(mode=0o700)
    security = json.loads(
        run(docker + ["info", "--format", "{{json .SecurityOptions}}"])
    )
    require(isinstance(security, list))
    user = (
        "0:0"
        if any("rootless" in x for x in security)
        else str(getattr(os, "getuid", lambda: 0)())
        + ":"
        + str(getattr(os, "getgid", lambda: 0)())
    )
    c = dict(
        version=1,
        instance=data["instance"],
        port=port,
        username="mail-" + data["instance"],
        password=secrets.token_urlsafe(32),
        enabled=False,
        container_user=user,
        sha256={},
    )
    material = json.loads(
        run(
            command(data, docker) + ["exec", "-T", "api", "python", "-c", SCRIPT],
            raw=json.dumps(
                {k: c[k] for k in ["instance", "username", "password"]}
            ).encode(),
        )
    )
    require(isinstance(material, dict) and set(material) == FILES)
    for name, text in material.items():
        require(isinstance(text, str) and 0 < len(text) <= 1024 * 1024)
        private(
            root / name,
            text.encode(),
            public=name in {"root-ca.pem", "smtp-cert.pem", "ca-bundle.pem"},
        )
    private(
        root / "compose.json",
        (json.dumps(overlay(data, c, root), indent=2) + "\n").encode(),
    )
    c["sha256"] = {
        n: hashlib.sha256((root / n).read_bytes()).hexdigest()
        for n in FILES | {"compose.json"}
    }
    save_config(c)
    return c


def prepare_image(docker):
    for attempt in range(1, 4):
        try:
            r = subprocess.run(
                docker + ["pull", "--quiet", IMAGE],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=45,
                check=False,
            )
            require(len(r.stdout) + len(r.stderr) <= 16384)
            if r.returncode == 0:
                break
            retry = ci_test_dependencies.retryable(r.stderr.decode(errors="replace"))
        except subprocess.TimeoutExpired:
            retry = True
        require(retry and attempt < 3)
        time.sleep(attempt)
    digests = json.loads(
        run(
            docker + ["image", "inspect", "--format", "{{json .RepoDigests}}", IMAGE],
            timeout=30,
        )
    )
    require(
        isinstance(digests, list)
        and any(x.endswith("@" + IMAGE.split("@")[1]) for x in digests)
    )
    run(
        docker + ["build", "--network=none", "--tag", RUNTIME_IMAGE, "-"],
        raw=RUNTIME_RECIPE.encode(),
        timeout=90,
    )
    runtime_id = json.loads(
        run(
            docker + ["image", "inspect", "--format", "{{json .Id}}", RUNTIME_IMAGE],
            timeout=30,
        )
    )
    require(
        isinstance(runtime_id, str)
        and re.fullmatch("sha256:[a-f0-9]{64}", runtime_id) is not None
    )
    return {
        "reference": IMAGE,
        "runtime_reference": RUNTIME_IMAGE,
        "runtime_id": runtime_id,
        "recipe_sha256": RECIPE_SHA256,
        "attempts": attempt,
        "resolved_digest": IMAGE.split("@")[1],
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ValueError("El buzón local rechazó una redirección")


def mailbox(data, path="/api/v1/messages", *, authenticated=True):
    c = load(data)
    require(path.startswith("/api/v1/") and "\r" not in path and "\n" not in path)
    headers = {"Accept": "application/json"}
    if authenticated:
        headers["Authorization"] = (
            "Basic "
            + base64.b64encode((c["username"] + ":" + c["password"]).encode()).decode()
        )
    req = Request("http://127.0.0.1:" + str(c["port"]) + path, headers=headers)
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(
            req, timeout=10
        ) as response:
            require(response.status == 200)
            raw = response.read(1024 * 1024 + 1)
            require(len(raw) <= 1024 * 1024)
            return 200, json.loads(raw)
    except HTTPError as error:
        return error.code, None


def check(data, docker):
    c = load(data)
    require(c["enabled"])
    require(mailbox(data, authenticated=False)[0] == 401 and mailbox(data)[0] == 200)
    probe = """import asyncio,json
from app.core.config import settings
from app.core.email_service import smtp_email_is_configured
import aiosmtplib
async def main():
 import ssl,certifi
 bad=aiosmtplib.SMTP(hostname=settings.SMTP_HOST,port=settings.SMTP_PORT,username=settings.SMTP_USER,password=settings.SMTP_PASSWORD,start_tls=True,use_tls=False,validate_certs=True,tls_context=ssl.create_default_context(cafile=certifi.where()),timeout=10)
 try:
  await bad.connect()
 except Exception as error:
  assert 'CERTIFICATE_VERIFY_FAILED' in str(error) or isinstance(error,ssl.SSLCertVerificationError)
 else:raise AssertionError('Untrusted test CA was accepted')
 finally:bad.close()
 assert smtp_email_is_configured() and settings.SMTP_TLS and not settings.SMTP_SSL
 c=aiosmtplib.SMTP(hostname=settings.SMTP_HOST,port=settings.SMTP_PORT,username=settings.SMTP_USER,password=settings.SMTP_PASSWORD,start_tls=True,use_tls=False,validate_certs=True,timeout=10)
 try:
  await c.connect();await c.quit()
 finally:c.close()
 print('TLS_AUTH_OK')
asyncio.run(main())"""
    result = run(
        command(data, docker) + ["exec", "-T", "api", "python", "-c", probe], timeout=30
    )
    require(result.strip() == b"TLS_AUTH_OK")
    return {
        "tls_verified": True,
        "smtp_authenticated": True,
        "mailbox_auth_required": True,
        "external_mail_sent": False,
        "untrusted_certificate_rejected": True,
    }


def up(data, docker, port=3099):
    c = initialize(data, docker, port)
    previous = c["enabled"]
    dependency = prepare_image(docker)
    full = command(data, docker, force_overlay=True)
    changed = False
    try:
        run(
            full
            + [
                "up",
                "--no-build",
                "--detach",
                "--wait",
                "--wait-timeout",
                "90",
                "--no-deps",
                "test-mail",
            ],
            timeout=120,
        )
        c["enabled"] = True
        save_config(c)
        changed = True
        run(
            full
            + [
                "up",
                "--no-build",
                "--detach",
                "--wait",
                "--wait-timeout",
                "180",
                "--no-deps",
                "--force-recreate",
                "api",
            ],
            timeout=210,
        )
        result = check(data, docker)
    except Exception:
        c["enabled"] = previous
        save_config(c)
        try:
            if changed:
                run(
                    command(data, docker)
                    + [
                        "up",
                        "--no-build",
                        "--detach",
                        "--wait",
                        "--wait-timeout",
                        "180",
                        "--no-deps",
                        "--force-recreate",
                        "api",
                    ],
                    timeout=210,
                )
        finally:
            if not previous:
                run(full + ["stop", "test-mail"], timeout=30)
        raise
    return {"dependency": dependency, **result}


def disable(data, docker):
    c = load(data)
    if not c["enabled"]:
        return {"disabled": True, "volumes_and_mail_retained": True}
    full = command(data, docker, force_overlay=True)
    c["enabled"] = False
    save_config(c)
    try:
        run(
            command(data, docker)
            + [
                "up",
                "--no-build",
                "--detach",
                "--wait",
                "--wait-timeout",
                "180",
                "--no-deps",
                "--force-recreate",
                "api",
            ],
            timeout=210,
        )
    except Exception:
        c["enabled"] = True
        save_config(c)
        raise
    run(full + ["stop", "test-mail"], timeout=30)
    return {"disabled": True, "volumes_and_mail_retained": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["up", "check", "disable", "credentials", "image"])
    p.add_argument("--port", type=int, default=3099)
    a = p.parse_args()
    if a.action == "image":
        print(json.dumps(prepare_image(local_test.local_docker()), indent=2))
        return
    data, docker = target()
    if a.action == "up":
        up(data, docker, a.port)
        print(
            "Buzón privado local listo en http://127.0.0.1:"
            + str(load(data)["port"])
            + ". Consulta sus credenciales con este comando y la acción credentials."
        )
    elif a.action == "check":
        check(data, docker)
        print("SMTP con TLS verificado y autenticación; buzón privado disponible.")
    elif a.action == "disable":
        disable(data, docker)
        print("Correo local desactivado; credenciales, mensajes y datos conservados.")
    else:
        c = load(data)
        print(
            json.dumps(
                {
                    "url": "http://127.0.0.1:" + str(c["port"]),
                    "username": c["username"],
                    "password": c["password"],
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(
            "No se pudo completar el correo local; configuración y diagnósticos privados omitidos."
        ) from None
