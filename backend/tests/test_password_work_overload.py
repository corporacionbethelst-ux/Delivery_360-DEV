"""Actual account endpoints reject CPU overload without changing rows or documents."""

from datetime import timedelta
import pytest
from fastapi import HTTPException
from app.core import password_work as core
from app.core.password_work import PasswordWork
from app.models.user import User, utc_now_naive
from app.services import password_reset
from tests.test_password_work import occupied
from tests.test_account_hashing import hashing_db  # noqa: F401
from tests.test_admin_hashing import admin_accounts  # noqa: F401
from tests.test_password_login import login_db  # noqa: F401
from tests.test_private_documents import documents  # noqa: F401
from tests.test_document_uploads import submissions  # noqa: F401
from tests.test_fleet_assignment import fleet  # noqa: F401
from tests.test_user_preconditions import accounts  # noqa: F401
from tests.login_password_probe import login_probe  # noqa: F401
from tests import test_account_hashing as account_cases
from tests import test_admin_hashing as admin_cases
from tests import test_password_login as login_cases


@pytest.fixture
async def full_password_pool(monkeypatch):
    pool = PasswordWork(1)
    monkeypatch.setattr(core, "password_work", pool)
    async with occupied(pool):
        yield pool


def rejected(value):
    assert value.status_code == 503
    assert value.headers["Retry-After"] == "2"


@pytest.mark.parametrize("kind", ["public", "create", "update"])
async def test_account_overload_preserves_rows_and_files(
    hashing_db, full_password_pool, kind
):
    _, db, ctx, _ = hashing_db
    before = await account_cases.snapshot(db, ctx["root"])
    if kind == "public":
        result = await account_cases.act(hashing_db, kind)
        rejected(result)
    else:
        with pytest.raises(HTTPException) as error:
            await account_cases.act(hashing_db, kind)
        rejected(error.value)
    await db.rollback()
    assert await account_cases.snapshot(db, ctx["root"]) == before
    assert full_password_pool.snapshot()["running"] == 1


@pytest.mark.parametrize("kind", ["user", "rider", "password"])
async def test_admin_overload_preserves_accounts_credentials_fleet_and_audit(
    admin_accounts, full_password_pool, kind
):
    before = await admin_cases.snapshot(admin_accounts[1])
    rejected(await admin_cases.request(admin_accounts, kind))
    await admin_accounts[1].rollback()
    assert await admin_cases.snapshot(admin_accounts[1]) == before
    assert full_password_pool.snapshot()["running"] == 1


@pytest.mark.parametrize("entry", ["api", "facade"])
async def test_login_overload_does_not_issue_tokens_or_update_account(
    login_db, full_password_pool, entry
):
    before = await login_cases.rows(login_db)
    result = await login_cases.attempt(login_db, entry)
    rejected(result)
    if entry == "api":
        assert (
            "access_token" not in result.json() and "refresh_token" not in result.json()
        )
    await login_db.db.rollback()
    assert await login_cases.rows(login_db) == before
    assert full_password_pool.snapshot()["running"] == 1


async def test_reset_overload_preserves_reset_token_password_and_credential_epoch(
    login_db, full_password_pool
):
    f = login_db
    token = "a" * 43
    user = await f.db.get(User, f.uid)
    user.reset_token = password_reset.reset_token_digest(token)
    user.reset_token_expires = utc_now_naive() + timedelta(hours=1)
    await f.db.commit()
    before = await login_cases.rows(f)
    with pytest.raises(HTTPException) as error:
        await password_reset.consume_password_reset(
            f.db, token, "valid-new-password173"
        )
    rejected(error.value)
    await f.db.rollback()
    assert await login_cases.rows(f) == before
    assert full_password_pool.snapshot()["running"] == 1
