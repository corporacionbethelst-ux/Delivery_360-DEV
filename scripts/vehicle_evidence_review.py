"""Inspect a minimal vehicle key and optional original receipt offline; never authenticate it."""

import argparse
from datetime import date, datetime
import json
import re
from uuid import UUID

if __package__:
    from .report_io import read_report, write_report
else:
    from report_io import read_report, write_report


def exact(value, fields):
    if type(value) is not dict or set(value) != set(fields):
        raise ValueError("Invalid vehicle evidence shape")
    return value


def identity(value):
    if type(value) is not str or not re.fullmatch(
        r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", value
    ):
        raise ValueError("Invalid vehicle identity")
    return str(UUID(value))


def key_file(value):
    exact(value, ["schema", "version", "actor_id", "request_key"])
    if (
        value["schema"] != "delivery360.vehicle-creation-key"
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise ValueError("Invalid key version")
    return identity(value["actor_id"]), identity(value["request_key"])


def original(value):
    exact(
        value, ["plate", "type", "model", "color", "year", "insurance_expiry", "notes"]
    )
    if (
        type(value["plate"]) is not str
        or not re.fullmatch(r"[A-Z0-9-]{1,20}", value["plate"])
        or value["type"] not in ["MOTO", "AUTO", "BICICLETA", "FURGONETA"]
    ):
        raise ValueError("Invalid original vehicle")
    ws = "\u0009\u000a\u000b\u000c\u000d \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
    for field, limit in [("model", 100), ("color", 50)]:
        text = value[field]
        if (
            type(text) is not str
            or not text.strip(ws)
            or text != text.strip(ws)
            or len(text.encode("utf-16-le")) // 2 > limit
        ):
            raise ValueError("Invalid original text")
    if type(value["year"]) is not int or not 1900 <= value["year"] <= 2100:
        raise ValueError("Invalid original year")
    if value["insurance_expiry"] is not None:
        day = value["insurance_expiry"]
        if (
            type(day) is not str
            or not re.fullmatch(r"\d{4}-\d\d-\d\d", day)
            or date.fromisoformat(day).isoformat() != day
        ):
            raise ValueError("Invalid original date")
    if value["notes"] is not None and (
        type(value["notes"]) is not str
        or len(value["notes"].encode("utf-16-le")) // 2 > 5000
    ):
        raise ValueError("Invalid original notes")


def review(key, receipt=None):
    actor, request = key_file(key)
    if receipt is not None:
        exact(
            receipt,
            [
                "schema",
                "version",
                "receipt",
                "authenticity_verified",
                "current_state_verified",
            ],
        )
        if (
            receipt["schema"] != "delivery360.vehicle-creation-evidence"
            or type(receipt["version"]) is not int
            or receipt["version"] != 1
            or receipt["authenticity_verified"] is not False
            or receipt["current_state_verified"] is not False
        ):
            raise ValueError("Invalid evidence envelope")
        r = exact(
            receipt["receipt"],
            [
                "version",
                "actor_id",
                "request_key",
                "vehicle_id",
                "created_at",
                "original",
                "current_state_verified",
            ],
        )
        if (
            type(r["version"]) is not int
            or r["version"] != 1
            or r["current_state_verified"] is not False
            or (identity(r["actor_id"]), identity(r["request_key"])) != (actor, request)
        ):
            raise ValueError("Evidence does not match key")
        identity(r["vehicle_id"])
        created = r["created_at"]
        if type(created) is not str or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z", created
        ):
            raise ValueError("Invalid original timestamp")
        datetime.fromisoformat(created.replace("Z", "+00:00"))
        original(r["original"])
    return dict(
        schema="delivery360.vehicle-evidence-review",
        version=1,
        key_shape_valid=True,
        receipt_shape_valid=receipt is not None,
        identities_match=receipt is not None,
        authenticity_verified=False,
        current_state_verified=False,
        acceptance_verified=False,
        changes_readiness=False,
        network_requests=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", required=True)
    parser.add_argument("--receipt")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        key, _ = read_report(args.key, limit=4096)
        receipt = read_report(args.receipt, limit=65536)[0] if args.receipt else None
        if args.receipt and receipt is None:
            raise ValueError("Invalid receipt")
        result = review(key, receipt)
        write_report(args.output, result)
    except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
        parser.exit(
            2,
            "No se pudo revisar la evidencia privada del vehículo. Se conserva el archivo original.\n",
        )
    print(
        "Revisión offline completada; autenticidad, estado y aceptación siguen sin verificar."
    )


if __name__ == "__main__":
    main()
