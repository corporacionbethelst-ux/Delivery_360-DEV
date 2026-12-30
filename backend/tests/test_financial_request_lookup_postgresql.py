"""Original request discovery with real SQL, strict ownership and no writes."""

from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.security import create_access_token
from app.models.audit_log import AuditLog
from app.models.customer_collection import CustomerCollection, CustomerCollectionReview
from app.models.customer_refund import CustomerRefund, CustomerRefundEvent
from app.models.order import Order
from tests.test_customer_refunds_postgresql import (
    refund_db,
    collection_db,
    quote_db,
    currency_db,
    paid,
    request,
    event,
    execute,
    act,
    call,
    path,
    collect_call,
)  # noqa: F401


async def scenario(f):
    original = await paid(f, ves=True)
    verified = collect_call(f, "GET", "/" + original["id"], role="GERENTE")
    body = request(original)
    refund = call(f, "POST", path(f), body, status=201)
    approval = event()
    applied = act(f, refund, approval)["applied_event"]
    return [
        (
            "collection_declare",
            original["request_key"],
            "OPERADOR",
            original["id"],
        ),
        (
            "collection_review",
            verified["review"]["request_key"],
            "GERENTE",
            verified["review"]["id"],
        ),
        (
            "refund_request",
            body["request_key"],
            "OPERADOR",
            refund["id"],
        ),
        (
            "refund_event",
            approval["request_key"],
            "GERENTE",
            applied["id"],
        ),
    ], original, refund


def lookup(f, kind, key, role, *, order=None, status=200):
    url = "/api/v1/financial-requests/orders/" + str(order or f[2]["order"])
    url += "/" + kind + "/" + key
    response = f[0].get(
        url,
        headers={"Authorization": "Bearer " + create_access_token(f[2][role])},
    )
    assert response.status_code == status, response.text
    if status in (200, 404):
        assert response.headers["cache-control"] == "no-store"
    return response.json()


async def snapshot(f):
    result = {}
    async with f[1]() as db:
        for model in (
            CustomerCollection,
            CustomerCollectionReview,
            CustomerRefund,
            CustomerRefundEvent,
            Order,
            AuditLog,
        ):
            table_name = model.__tablename__
            query = text(f"SELECT to_jsonb(t) FROM {table_name} t ORDER BY id")
            rows = await db.execute(query)
            result[model.__tablename__] = rows.scalars().all()
    return result


@pytest.mark.asyncio
@pytest.mark.parametrize("index", range(4))
async def test_all_four_original_references_are_exact_private_read_only(
    refund_db, index
):
    f = refund_db
    cases, original, refund = await scenario(f)
    kind, key, role, record_id = cases[index]
    before = await snapshot(f)
    found = lookup(f, kind, key, role)
    assert set(found) == {
        "version",
        "scope",
        "bank_verified",
        "kind",
        "request_key",
        "actor_id",
        "order_id",
        "record_id",
        "collection_id",
        "refund_id",
        "action",
        "revision",
    }
    assert found == {
        "version": 1,
        "scope": "manual_financial_request",
        "bank_verified": False,
        "kind": kind,
        "request_key": key,
        "actor_id": str(f[2][role]),
        "order_id": str(f[2]["order"]),
        "record_id": record_id,
        "collection_id": original["id"],
        "refund_id": refund["id"] if kind.startswith("refund_") else None,
        "action": "APROBAR" if kind == "refund_event" else None,
        "revision": 1 if kind == "refund_event" else None,
    }
    assert lookup(f, kind, key, role) == found
    assert await snapshot(f) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("index", range(4))
async def test_foreign_actor_order_and_unknown_key_share_the_same_absence(
    refund_db, index
):
    f = refund_db
    cases, _, _ = await scenario(f)
    kind, key, role, _ = cases[index]
    before = await snapshot(f)
    other = "SUPERADMIN"
    unknown = lookup(f, kind, str(uuid4()), role, status=404)
    assert lookup(f, kind, key, other, status=404) == unknown
    assert lookup(f, kind, key, role, order=uuid4(), status=404) == unknown
    assert lookup(f, kind, key, "OTHER", status=404) == unknown
    assert await snapshot(f) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["CLIENTE", "REPARTIDOR"])
async def test_non_financial_roles_cannot_probe_request_keys(refund_db, role):
    lookup(refund_db, "collection_declare", str(uuid4()), role, status=403)


@pytest.mark.asyncio
async def test_absence_before_commit_does_not_preclude_later_discovery(refund_db):
    f = refund_db
    original = await paid(f)
    body = request(original)
    lookup(f, "refund_request", body["request_key"], "OPERADOR", status=404)
    row = call(f, "POST", path(f), body, status=201)
    assert lookup(f, "refund_request", body["request_key"], "OPERADOR")[
        "record_id"
    ] == row["id"]


@pytest.mark.asyncio
async def test_old_event_reference_remains_original_after_later_events(refund_db):
    f = refund_db
    cases, _, refund = await scenario(f)
    kind, key, role, record_id = cases[3]
    act(f, refund, execute(refund), role="SUPERADMIN")
    act(f, refund, event("VERIFICAR_DEVOLUCION", 2))
    before = await snapshot(f)
    found = lookup(f, kind, key, role)
    assert found["record_id"] == record_id
    assert found["action"] == "APROBAR"
    assert found["revision"] == 1
    assert call(f, "GET", "/" + refund["id"], role="GERENTE")["state"] == "DEVUELTA"
    assert await snapshot(f) == before


@pytest.mark.asyncio
async def test_demoted_operator_cannot_recover_a_foreign_collection_review(refund_db):
    f = refund_db
    cases, _, _ = await scenario(f)
    kind, key, role, _ = cases[1]
    async with f[1]() as db:
        await db.execute(
            text("UPDATE users SET role='OPERADOR' WHERE id=:id"),
            {"id": f[2][role]},
        )
        await db.commit()
    lookup(f, kind, key, role, status=404)


@pytest.mark.asyncio
async def test_key_and_kind_validation_and_anonymous_denial(refund_db):
    f = refund_db
    lookup(f, "collection_declare", "not-a-key", "OPERADOR", status=422)
    lookup(f, "unknown", str(uuid4()), "OPERADOR", status=422)
    response = f[0].get(
        "/api/v1/financial-requests/orders/"
        + str(f[2]["order"]) + "/collection_declare/" + str(uuid4())
    )
    assert response.status_code in (401, 403)
