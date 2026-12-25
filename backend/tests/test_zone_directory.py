"""Portable read contracts: bounded queries, literal search, one additive read."""

import pytest
from sqlalchemy import select
from types import SimpleNamespace
from uuid import uuid4
from sqlalchemy.dialects import postgresql
from app.models.zone import Zone
from app.services.zone_directory import (
    normalized,
    statement,
    stat_columns,
    directory,
    legacy_statement,
)
from unittest.mock import AsyncMock


def test_query_is_parameterized_literal_search_and_contains_no_writes():
    q = statement(normalized(search="  x%_!'  "), 100, 500)
    sql = str(q.compile(dialect=postgresql.dialect()))
    assert "matching_zones" in sql and "zone_page_metrics" in sql
    assert "ESCAPE" in sql and "x%_!'" not in sql
    assert not any(
        word in sql for word in ["INSERT INTO", "DELETE FROM", "UPDATE zones"]
    )
    assert normalized(search=" x ")["search"] == "x"


def test_legacy_metrics_remain_in_the_same_select_with_no_join_multiplication():
    sql = str(select(Zone, *stat_columns(Zone)).compile(dialect=postgresql.dialect()))
    assert "count(riders.id)" in sql and "count(orders.id)" in sql
    assert "upper(riders.operating_zone) = upper(zones.code)" in sql
    assert "upper(riders.operating_zone) = upper(zones.name)" in sql
    assert sql.count("JOIN riders") == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("limit,offset", [(0, 0), (101, 0), (50, -1), (50, 2147483648)])
async def test_bad_page_bounds_fail_before_database(limit, offset):
    db = AsyncMock()
    with pytest.raises(ValueError):
        await directory(db, limit=limit, offset=offset)
    db.execute.assert_not_awaited()


@pytest.mark.parametrize(
    "active,priority",
    [(True, None), (False, None), (None, True), (None, False), (None, None)],
)
def test_optional_filters_keep_false_distinct_from_unfiltered(active, priority):
    q = normalized(active, priority)
    sql = str(statement(q, 50, 0).compile(dialect=postgresql.dialect())).split(
        "zone_page AS"
    )[0]
    assert ("zones.is_active IS true" in sql) == (active is True)
    assert ("zones.is_active IS false" in sql) == (active is False)
    assert ("zones.is_priority IS true" in sql) == (priority is True)
    assert ("zones.is_priority IS false" in sql) == (priority is False)


def test_legacy_names_keep_python_uppercase_as_bound_values():
    q = legacy_statement([SimpleNamespace(id=uuid4(), name="straße", code="code")])
    compiled = q.compile(dialect=postgresql.dialect())
    assert "STRASSE" in compiled.params.values() and "CODE" in compiled.params.values()
    assert "straße" not in str(compiled) and "STRASSE" not in str(compiled)


def test_new_metrics_use_only_direct_zone_identity():
    sql = str(statement(normalized(), 50, 0).compile(dialect=postgresql.dialect()))
    assert "riders.operating_zone" not in sql and "riders.zone_id = zone_page.id" in sql
