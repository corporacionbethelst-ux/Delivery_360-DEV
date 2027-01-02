"""Upgrade a real legacy channel enum without replacing rows or old labels."""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from tests.test_wallet_postgresql import pg_wallets  # noqa: F401

spec = importlib.util.spec_from_file_location(
    "whatsapp_channel_revision",
    Path(__file__).parents[1] / "alembic/versions/20270101_whatsapp_channel.py",
)
revision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(revision)


@pytest.mark.asyncio
async def test_additive_channel_migration_preserves_old_rows_and_is_idempotent(pg_wallets):
    sessions, _, _ = pg_wallets
    engine = sessions.kw["bind"]
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TYPE notificationchannel AS ENUM ('PUSH','SMS','EMAIL','IN_APP')"))
        await conn.execute(text("CREATE TABLE old_channel_probe (id integer primary key, channel notificationchannel, payload text)"))
        await conn.execute(text("INSERT INTO old_channel_probe VALUES (1,'SMS','historical exact payload')"))
        before = await conn.scalar(text("SELECT to_jsonb(p)::text FROM old_channel_probe p"))
    for _ in range(2):
        async with engine.connect() as conn:
            def apply(c):
                with Operations.context(MigrationContext.configure(c)):
                    revision.upgrade()
            await conn.run_sync(apply)
    async with engine.begin() as conn:
        labels = (await conn.execute(text("SELECT unnest(enum_range(NULL::notificationchannel))::text"))).scalars().all()
        assert labels == ["PUSH", "SMS", "EMAIL", "IN_APP", "WHATSAPP"]
        assert await conn.scalar(text("SELECT to_jsonb(p)::text FROM old_channel_probe p")) == before
        await conn.execute(text("INSERT INTO old_channel_probe VALUES (2,'WHATSAPP','new allowed channel')"))
    with pytest.raises(RuntimeError, match="Conservar"):
        revision.downgrade()
    async with engine.connect() as conn:
        assert await conn.scalar(text("SELECT count(*) FROM old_channel_probe")) == 2
