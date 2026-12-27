"""Ephemeral test-only PKI. No keys or certificates are committed to the repository."""

import base64
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import tempfile
import time


@lru_cache(maxsize=1)
def tls_material():
    def run(*arguments):
        subprocess.run(
            ["openssl", *arguments],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            cwd=directory,
        )

    with tempfile.TemporaryDirectory(prefix="delivery360-test-pki-") as directory:
        root = Path(directory)
        run(
            "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", "ca.key", "-out", "ca.pem", "-days", "5",
            "-subj", "/CN=Delivery360 ephemeral test CA",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
        )
        for name in ("intermediate", "server", "other"):
            run(
                "req", "-new", "-newkey", "rsa:2048", "-nodes",
                "-keyout", name + ".key", "-out", name + ".csr",
                "-subj", "/CN=" + name,
            )
        (root / "intermediate.ext").write_text(
            "basicConstraints=critical,CA:TRUE,pathlen:0\n"
            "keyUsage=critical,keyCertSign,cRLSign\n"
        )
        run(
            "x509", "-req", "-in", "intermediate.csr",
            "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "2",
            "-out", "intermediate.pem", "-days", "4",
            "-extfile", "intermediate.ext",
        )
        for name, purpose, serial in (
            ("server", "serverAuth", "3"),
            ("client", "clientAuth", "4"),
        ):
            (root / (name + ".ext")).write_text(
                "basicConstraints=critical,CA:FALSE\n"
                "keyUsage=critical,digitalSignature,keyEncipherment\n"
                "extendedKeyUsage=" + purpose + "\n"
                "subjectAltName=DNS:app.delivery360.com,DNS:staging.delivery360.com\n"
            )
            run(
                "x509", "-req", "-in", "server.csr",
                "-CA", "intermediate.pem", "-CAkey", "intermediate.key",
                "-set_serial", serial, "-out", name + ".pem", "-days", "2",
                "-extfile", name + ".ext",
            )
        values = {
            "ca": (root / "ca.pem").read_bytes(),
            "leaf": (root / "server.pem").read_bytes(),
            "intermediate": (root / "intermediate.pem").read_bytes(),
            "key": (root / "server.key").read_bytes(),
            "other_key": (root / "other.key").read_bytes(),
            "client": (root / "client.pem").read_bytes(),
            "now": int(time.time()),
        }
        values["chain"] = values["leaf"] + values["intermediate"]
        values["client_chain"] = values["client"] + values["intermediate"]
        return values


def tls_secret(certificate=None, key=None):
    material = tls_material()
    return {
        "type": "kubernetes.io/tls",
        "data": {
            "tls.crt": base64.b64encode(
                material["chain"] if certificate is None else certificate
            ).decode("ascii"),
            "tls.key": base64.b64encode(
                material["key"] if key is None else key
            ).decode("ascii"),
        },
    }


def write_test_ca(directory):
    path = Path(directory) / "test-ca.pem"
    path.write_bytes(tls_material()["ca"])
    os.chmod(path, 0o600)
    return str(path)
