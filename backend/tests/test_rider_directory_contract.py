"""Read-position compatibility, literal search and exclusion of sensitive columns."""

from datetime import datetime
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from app.services.rider_directory import normalized, directory_statement
from app.services.vehicle_inventory import cursor_encode, cursor_decode


@pytest.mark.parametrize(
    "stamp",
    [datetime(1, 1, 1), datetime(2026, 1, 1), datetime(2026, 12, 24, 12, 1, 1, 123456)],
)
def test_shared_canonical_position_roundtrip(stamp):
    f = normalized("ACTIVO", True, False, " test ")
    id = uuid4()
    key = cursor_encode(stamp, id, f)
    assert cursor_decode(key, f) == (stamp, id)


@pytest.mark.parametrize(
    "other",
    [
        dict(status="INACTIVO"),
        dict(online=False),
        dict(account_active=True),
        dict(search="other"),
    ],
)
def test_positions_are_bound_to_all_directory_filters(other):
    f = normalized("ACTIVO", True, False, "name")
    key = cursor_encode(datetime(2026, 1, 1), uuid4(), f)
    with pytest.raises(HTTPException):
        cursor_decode(key, {**f, **other})


def test_vehicle_positions_cannot_be_used_for_directory():
    from app.services.vehicle_inventory import normalized as vf

    key = cursor_encode(datetime(2026, 1, 1), uuid4(), vf())
    with pytest.raises(HTTPException):
        cursor_decode(key, normalized())


def test_query_has_no_sensitive_columns_or_writes_and_search_is_bound():
    sql = str(
        directory_statement(normalized(search="X%_!'"), 50).compile(
            dialect=postgresql.dialect()
        )
    )
    assert (
        sql.startswith("WITH ")
        and "LEFT OUTER JOIN users" in sql
        and "coalesce" in sql
        and "ESCAPE" in sql
    )
    for word in [
        "wallet_balance",
        "pending_balance",
        "hashed_password",
        "email",
        "phone",
        "cpf",
        "cnh",
        "last_lat",
        "last_lng",
        "INSERT INTO",
        "UPDATE riders",
        "DELETE FROM",
    ]:
        assert word not in sql
    assert "X%_!'" not in sql
