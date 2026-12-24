"""Strict read positions and a single PostgreSQL statement, independent of storage."""

from datetime import datetime
from uuid import uuid4
import base64
import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from app.services.vehicle_inventory import (
    normalized,
    cursor_encode,
    cursor_decode,
    statement,
)


def test_canonical_cursor_roundtrip_and_filter_binding():
    f = normalized("MOTO", "ACTIVO", " test ", True)
    dt = datetime(2026, 12, 24, 0, 0, 0, 123456)
    id = uuid4()
    key = cursor_encode(dt, id, f)
    assert cursor_decode(key, f) == (dt, id)
    with pytest.raises(HTTPException):
        cursor_decode(key, normalized(search="other"))


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "a",
        "null",
        "%%%%",
        "eyJ2ZXJzaW9uIjp0cnVlfQ",
        "a" * 2049,
        "eyJ4IjpbW1tbW1tbW1tdXV1dXV1dXX0",
    ],
)
def test_untrusted_cursor_fails_closed(bad):
    with pytest.raises(HTTPException) as e:
        cursor_decode(bad, normalized())
    assert (
        e.value.status_code == 422
        and e.value.headers["Cache-Control"] == "private, no-store"
    )


def test_cursor_rejects_extra_properties_and_noncanonical_encoding():
    f = normalized()
    key = cursor_encode(datetime(2026, 1, 1), uuid4(), f)
    for value in [
        key + "=",
        base64.urlsafe_b64encode(b'{"version":1,"id":null}').decode().rstrip("="),
    ]:
        with pytest.raises(HTTPException):
            cursor_decode(value, f)


def test_search_is_bound_literal_and_query_has_no_writes():
    s = statement(normalized(search="x%_!'"), 25)
    sql = str(s.compile(dialect=postgresql.dialect()))
    assert (
        sql.startswith("WITH ")
        and "matching_inventory" in sql
        and "inventory_page" in sql
    )
    assert "ESCAPE" in sql and "x%_!'" not in sql
    assert all(
        word not in sql for word in ["INSERT INTO", "UPDATE vehicles", "DELETE FROM"]
    )
