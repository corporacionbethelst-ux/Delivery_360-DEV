"""Actual isolated worker, PostgreSQL rows, physical eligibility and safe cleanup."""

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from app.models.rider_document import RiderDocument
from tests.test_delivery_financial_postgresql import payment_db
from tests.test_order_pricing_exact import install

ROOT = Path(__file__).resolve().parents[2]


def worker_module():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        spec = importlib.util.spec_from_file_location(
            "mixed182_worker", ROOT / "scripts/rider_mixed_documents.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.pop(0)


def test_mixed_document_worker_resolves_models_in_a_fresh_process():
    code = """
import sys
sys.path.insert(0,sys.argv[1])
from scripts.rider_mixed_documents import SCRIPT
exec(compile(SCRIPT.split('async def main():')[0],'mixed_worker_imports','exec'),{})
from sqlalchemy.orm import configure_mappers
configure_mappers()
print('MIXED_MAPPERS_READY')
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(ROOT)],
        cwd=ROOT / "backend",
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, "Mixed worker model initialization failed"
    assert result.stdout.strip() == "MIXED_MAPPERS_READY"


async def exercise_worker(payment_db, monkeypatch, tmp_path, unknown=False):
    client, sessions, _ = payment_db
    engine = sessions.kw["bind"]
    await install(engine)
    async with engine.begin() as connection:
        await connection.run_sync(RiderDocument.__table__.create)
        await connection.execute(
            text("CREATE TABLE local_test_instance(id TEXT PRIMARY KEY)")
        )
        await connection.execute(
            text("INSERT INTO local_test_instance VALUES ('aaaaaaaaaaaaaaaa')")
        )
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "uploads" / "documents"
    root.mkdir(parents=True)
    original = root / "original.pdf"
    original.write_bytes(b"original document bytes")

    async def snapshot():
        async with sessions() as db:
            return {
                table: list(
                    await db.scalars(
                        text(f"SELECT row_to_json(t)::text FROM {table} t ORDER BY id")
                    )
                )
                for table in ["users", "riders", "orders", "rider_documents"]
            }

    before = await snapshot()
    document_module = worker_module()
    rider_capacity_fixture = sys.modules[document_module.validate_context.__module__]
    rows, docs = {}, {}
    exec(rider_capacity_fixture.SCRIPT.split("# Private framed protocol")[0], rows)
    exec(
        document_module.SCRIPT.split("from contextlib import redirect_stdout")[0], docs
    )
    for namespace in [rows, docs]:
        namespace["AsyncSessionLocal"] = sessions
        namespace["engine"] = SimpleNamespace(dispose=AsyncMock())
        monkeypatch.setattr(namespace["settings"], "ENVIRONMENT", "testing")
    context = dict(run_id=str(uuid4()), instance="a" * 16)

    async def command(namespace, action):
        monkeypatch.setattr(
            sys, "stdin", io.StringIO(json.dumps({**context, "action": action}))
        )
        return await namespace["main"]()

    try:
        seeded = await command(rows, "seed")
        assert len(seeded["sessions"]) == 50
        # A committed seed whose framed output is lost can be cleaned using context alone.
        assert await command(docs, "seed") == dict(
            approved_documents=200, physical_files=200, eligible_riders=50
        )
        if not unknown:
            session = seeded["sessions"][0]
            headers = {"Authorization": "Bearer " + session["access_token"]}
            ack = client.patch(
                f"/api/v1/riders/{session['rider_id']}/heartbeat",
                json={"lat": 10.0, "lng": -66.0},
                headers=headers,
            )
            assert ack.status_code == 200, ack.text
            profile = client.get("/api/v1/riders/me", headers=headers)
            assert profile.status_code == 200, profile.text
            row = profile.json()
            assert (
                row["id"] == session["rider_id"]
                and row["user_id"] == session["user_id"]
            )
            assert (row["last_lat"], row["last_lng"]) == (10.0, -66.0)
            assert datetime.fromisoformat(row["last_location_at"]).replace(
                tzinfo=timezone.utc
            ) == datetime.fromisoformat(ack.json()["timestamp"].replace("Z", "+00:00"))
            orders = client.get(
                "/api/v1/orders/my/page?limit=20&offset=0", headers=headers
            )
            assert orders.status_code == 200, orders.text
            assert (
                orders.json()["total"] == 1
                and orders.json()["items"][0]["id"] == session["order_id"]
            )
        current = await snapshot()
        assert [len(current[t]) - len(before[t]) for t in before] == [50, 50, 50, 200]
        assert len(list(root.rglob("*.pdf"))) == 201
        if unknown:
            plan = document_module.document_plan(context["run_id"], context["instance"])
            unowned = root / plan[-1]["rider_id"] / "foreign.txt"
            unowned.write_bytes(b"foreign")
            with pytest.raises(ValueError):
                await command(docs, "cleanup")
            assert await snapshot() == current
            assert unowned.read_bytes() == b"foreign"
            unowned.unlink()
        assert await command(docs, "cleanup") == dict(
            remaining_document_rows=0, remaining_document_folders=0
        )
        assert await command(docs, "cleanup") == dict(
            remaining_document_rows=0, remaining_document_folders=0
        )
        assert await command(rows, "cleanup") == dict(remaining_fixture_rows=0)
    finally:
        # Do not use the cascading legacy cleanup unless document ownership was verified.
        assert await command(docs, "cleanup") == dict(
            remaining_document_rows=0, remaining_document_folders=0
        )
        assert await command(rows, "cleanup") == dict(remaining_fixture_rows=0)
    assert await snapshot() == before
    assert list(root.iterdir()) == [original]
    assert original.read_bytes() == b"original document bytes"


@pytest.mark.asyncio
async def test_mixed_worker_approves_real_files_and_cleans_after_lost_seed_ack(
    payment_db, monkeypatch, tmp_path
):
    await exercise_worker(payment_db, monkeypatch, tmp_path)


@pytest.mark.asyncio
async def test_mixed_worker_refuses_unknown_files_before_any_row_deletion(
    payment_db, monkeypatch, tmp_path
):
    await exercise_worker(payment_db, monkeypatch, tmp_path, unknown=True)
