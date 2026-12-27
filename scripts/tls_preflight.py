"""Read-only TLS prerequisites for an explicitly confirmed Kubernetes deployment.

Uses the platform TLS implementation and trust store; never changes the cluster.
Private PEM data exists only in a private temporary directory during validation.
"""

import base64
import binascii
import os
from pathlib import Path
import re
import ssl
import subprocess
import tempfile
import time

MAX_PEM_BYTES = 128 * 1024
MIN_VALIDITY_SECONDS = 24 * 60 * 60
ERROR = "TLS prerequisite verification failed; check the secret, trust, hostname and validity"


def validate_hostname(host):
    """Accept one DNS name, without a scheme, port, wildcard or shell syntax."""
    if (
        not isinstance(host, str)
        or len(host) > 253
        or not re.fullmatch(
            r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
            host,
        )
    ):
        raise ValueError("A DNS hostname is required")


def _decode(value):
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 4 * ((MAX_PEM_BYTES + 2) // 3)
    ):
        raise ValueError(ERROR)
    decoded = base64.b64decode(value, validate=True)
    if not decoded or len(decoded) > MAX_PEM_BYTES:
        raise ValueError(ERROR)
    return decoded


def _private_file(path, data):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)


def validate_tls_secret(secret, hostname, *, now=None):
    """Require a matching key and a trusted server chain valid for at least 24h.

    OpenSSL verifies the hostname, chain and server purpose at both ends of the
    validity window. Normal OS CA configuration (including SSL_CERT_FILE for a
    managed private CA) applies. No leaf certificate is promoted to a trust root.
    The optional clock is for deterministic tests and has no CLI override.
    """
    try:
        validate_hostname(hostname)
        if not isinstance(secret, dict) or secret.get("type") != "kubernetes.io/tls":
            raise ValueError(ERROR)
        data = secret.get("data")
        if not isinstance(data, dict):
            raise ValueError(ERROR)
        certificate = _decode(data.get("tls.crt"))
        key = _decode(data.get("tls.key"))
        if (
            not certificate.lstrip().startswith(b"-----BEGIN CERTIFICATE-----")
            or b"ENCRYPTED" in key
            or b"Proc-Type:" in key
        ):
            raise ValueError(ERROR)
        current = int(time.time()) if now is None else now
        if type(current) is not int or current < 0:
            raise ValueError(ERROR)
        with tempfile.TemporaryDirectory(prefix="delivery360-tls-") as directory:
            cert_path = Path(directory) / "chain.pem"
            key_path = Path(directory) / "key.pem"
            _private_file(cert_path, certificate)
            _private_file(key_path, key)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            # An empty callback prevents a password prompt for encrypted keys.
            context.load_cert_chain(cert_path, key_path, password=lambda: "")
            for instant in (current, current + MIN_VALIDITY_SECONDS):
                subprocess.run(
                    [
                        "openssl",
                        "verify",
                        "-purpose",
                        "sslserver",
                        "-verify_hostname",
                        hostname,
                        "-attime",
                        str(instant),
                        "-untrusted",
                        str(cert_path),
                        str(cert_path),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
    except (
        ValueError,
        TypeError,
        OverflowError,
        OSError,
        binascii.Error,
        subprocess.SubprocessError,
    ):
        # Never include PEM, kubectl output, subprocess stderr or key passwords.
        raise ValueError(ERROR) from None
