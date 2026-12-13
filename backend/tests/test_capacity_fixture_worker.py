"""A clean fixture process must resolve all mapper relationships without app startup."""

import os
from pathlib import Path
import subprocess
import sys


def test_capacity_fixture_worker_resolves_models_in_a_fresh_process():
    fixture_path = (
        Path(__file__).resolve().parents[2] / "scripts/rider_capacity_fixture.py"
    )
    code = """
import importlib.util,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('capacity_fixture_worker',Path(sys.argv[1]))
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
# Run the actual worker's model imports, without main(), app.main or test fixtures.
prefix=module.SCRIPT.split('async def main():')[0]
exec(compile(prefix,'capacity_fixture_imports','exec'),{})
from sqlalchemy.orm import configure_mappers
configure_mappers()
print('MAPPERS_READY')
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(fixture_path)],
        cwd=fixture_path.parents[1] / "backend",
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert (
        result.returncode == 0
    ), "The isolated capacity worker could not initialize its ORM models"
    assert result.stdout.strip() == "MAPPERS_READY"


import importlib.util
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from tests.test_delivery_financial_postgresql import payment_db
from tests.test_order_pricing_exact import install


@pytest.mark.asyncio
async def test_capacity_fixture_worker_preserves_rows_with_real_pricing_trigger(
    payment_db, monkeypatch
):
    _, sessions, _ = payment_db
    engine = sessions.kw["bind"]
    await install(engine)
    async with engine.begin() as connection:
        await connection.execute(
            text("CREATE TABLE local_test_instance(id TEXT PRIMARY KEY)")
        )
        await connection.execute(
            text("INSERT INTO local_test_instance VALUES ('aaaaaaaaaaaaaaaa')")
        )

    async def snapshot():
        async with sessions() as db:
            return {
                table: list(
                    await db.scalars(
                        text(f"SELECT row_to_json(t)::text FROM {table} t ORDER BY id")
                    )
                )
                for table in ("users", "riders", "orders")
            }

    baseline = await snapshot()
    fixture_path = (
        Path(__file__).resolve().parents[2] / "scripts/rider_capacity_fixture.py"
    )
    spec = importlib.util.spec_from_file_location("capacity_fixture_pg", fixture_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    namespace = {}
    exec(module.SCRIPT.split("# Private framed protocol")[0], namespace)
    namespace["AsyncSessionLocal"] = sessions
    namespace["engine"] = SimpleNamespace(dispose=AsyncMock())
    monkeypatch.setattr(namespace["settings"], "ENVIRONMENT", "testing")
    context = {"run_id": str(uuid4()), "instance": "a" * 16}

    async def command(action):
        monkeypatch.setattr(
            sys, "stdin", io.StringIO(json.dumps({**context, "action": action}))
        )
        return await namespace["main"]()

    try:
        result = await command("seed")
        assert len(result["sessions"]) == 50
        assert len({session["access_token"] for session in result["sessions"]}) == 50
        seeded = await snapshot()
        assert [len(seeded[t]) - len(baseline[t]) for t in baseline] == [50, 50, 50]
        original_ids = {json.loads(row)["id"] for row in baseline["orders"]}
        for raw in seeded["orders"]:
            order = json.loads(raw)
            if order["id"] in original_ids:
                continue
            assert order["pricing_revision"] == 1
            assert str(order["total_exact"]) in {"2.00", "2.0", "2"}
            assert len(order["items"]) == len(order["items_exact"]) == 1
            assert order["items"][0]["subtotal"] == 1.0
    finally:
        assert await command("cleanup") == {"remaining_fixture_rows": 0}
    assert await snapshot() == baseline
