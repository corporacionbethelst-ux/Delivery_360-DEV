"""Validate selected Kubernetes runtime settings without logging or using credentials."""

import base64
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from backend.app.core.auth_configuration import (
    validate_auth_configuration,
    validate_jwt_algorithm,
)
from backend.app.core.business_calendar import DEFAULT_TIMEZONE, validate_timezone

MAX_VALUE_BYTES = 16 * 1024
ERROR_CODES = frozenset(
    {
        "RUNTIME_SECRET",
        "RUNTIME_DATABASE_URL",
        "RUNTIME_DATABASE_URL_SYNC",
        "RUNTIME_REDIS_URL",
        "RUNTIME_AUTH",
        "RUNTIME_TIMEZONE",
    }
)


class RuntimeSecretError(ValueError):
    """Only fixed public codes may cross the CLI error boundary."""

    def __init__(self, code):
        self.code = code if code in ERROR_CODES else "RUNTIME_SECRET"
        super().__init__("Runtime secret prerequisites could not be verified")


def _value(data, name, code, default=None):
    if name not in data and default is not None:
        return default
    try:
        value = data.get(name)
        if (
            not isinstance(value, str)
            or not value
            or len(value) > 4 * ((MAX_VALUE_BYTES + 2) // 3)
        ):
            raise ValueError()
        raw = base64.b64decode(value, validate=True)
        if not raw or len(raw) > MAX_VALUE_BYTES:
            raise ValueError()
        decoded = raw.decode("utf-8", errors="strict")
        if (
            not decoded.strip()
            or decoded != decoded.strip()
            or any(
                ord(character) < 32 or ord(character) == 127 for character in decoded
            )
        ):
            raise ValueError()
        return decoded
    except (TypeError, ValueError, UnicodeError):
        raise RuntimeSecretError(code) from None


def _connection(value, schemes, code, *, redis=False):
    try:
        if any(character.isspace() for character in value) or re.search(
            r"%(?![0-9a-fA-F]{2})", value
        ):
            raise ValueError()
        parsed = urlsplit(value)
        if (
            not any(value.startswith(scheme + "://") for scheme in schemes)
            or parsed.scheme not in schemes
            or not parsed.hostname
            or parsed.fragment
            or parsed.port is not None
            and not 1 <= parsed.port <= 65535
        ):
            raise ValueError()
        if redis:
            database = unquote(parsed.path, errors="strict").removeprefix("/")
            if database and not re.fullmatch(r"[0-9]+", database):
                raise ValueError()
            query = parse_qsl(parsed.query, keep_blank_values=True, errors="strict")
            databases = [item for key, item in query if key == "db"]
            if (
                len(databases) > 1
                or databases
                and not re.fullmatch(r"[0-9]+", databases[0])
            ):
                raise ValueError()
        elif not parsed.path.startswith("/") or parsed.path == "/":
            raise ValueError()
    except (TypeError, ValueError, UnicodeError):
        raise RuntimeSecretError(code) from None


def validate_runtime_secret(secret):
    """Check required connections and the existing production authentication policy.

    Both deployment environments require production-grade authentication. Local
    development settings retain their existing policy. Extra provider settings
    remain untouched. This performs no DNS, database, Redis or provider requests.
    """
    if not isinstance(secret, dict) or not isinstance(secret.get("data"), dict):
        raise RuntimeSecretError("RUNTIME_SECRET")
    data = secret["data"]
    try:
        validate_timezone(
            _value(
                data, "CELERY_TIMEZONE", "RUNTIME_TIMEZONE", default=DEFAULT_TIMEZONE
            )
        )
    except ValueError:
        raise RuntimeSecretError("RUNTIME_TIMEZONE") from None
    database = _value(data, "DATABASE_URL", "RUNTIME_DATABASE_URL")
    _connection(database, {"postgresql", "postgresql+asyncpg"}, "RUNTIME_DATABASE_URL")
    redis = _value(data, "REDIS_URL", "RUNTIME_REDIS_URL")
    _connection(redis, {"redis", "rediss"}, "RUNTIME_REDIS_URL", redis=True)
    if "DATABASE_URL_SYNC" in data:
        sync = _value(data, "DATABASE_URL_SYNC", "RUNTIME_DATABASE_URL_SYNC")
        _connection(
            sync, {"postgresql", "postgresql+psycopg2"}, "RUNTIME_DATABASE_URL_SYNC"
        )
    try:
        secret_key = _value(data, "SECRET_KEY", "RUNTIME_AUTH")
        algorithm = _value(data, "JWT_ALGORITHM", "RUNTIME_AUTH", default="HS256")
        legacy = _value(data, "ALGORITHM", "RUNTIME_AUTH", default="HS256")
        validate_jwt_algorithm(legacy)
        lifetimes = []
        for name, default in (
            ("ACCESS_TOKEN_EXPIRE_MINUTES", "30"),
            ("REFRESH_TOKEN_EXPIRE_DAYS", "7"),
        ):
            value = _value(data, name, "RUNTIME_AUTH", default=default)
            if not re.fullmatch(r"[0-9]+", value):
                raise ValueError()
            lifetimes.append(int(value))
        validate_auth_configuration(secret_key, algorithm, "production", *lifetimes)
    except (TypeError, ValueError, UnicodeError):
        raise RuntimeSecretError("RUNTIME_AUTH") from None
