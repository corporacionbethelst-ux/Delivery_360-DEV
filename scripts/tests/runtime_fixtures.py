"""Synthetic release inputs; never real connection or signing credentials."""

import base64


def runtime_secret(**changes):
    values = {
        "DATABASE_URL": "postgresql+asyncpg://test:test@database.example.invalid/delivery360",
        "REDIS_URL": "redis://cache.example.invalid:6379/0",
        "SECRET_KEY": "synthetic-release-only-" + "x" * 64,
    }
    values.update(changes)
    return {
        "type": "Opaque",
        "data": {
            name: base64.b64encode(value.encode("utf-8")).decode("ascii")
            for name, value in values.items()
        },
    }
