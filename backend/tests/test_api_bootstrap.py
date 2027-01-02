"""API identity, exact surface preservation and fresh-process startup fault tests."""

import importlib
import hashlib
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from types import ModuleType

import pytest
from fastapi import APIRouter

from app.main import app, create_app
from tests.api_surface_contract import api_surface

MODULES = (
    "auth",
    "orders",
    "riders",
    "telemetry",
    "tracking",
    "users",
    "roles",
    "audit",
    "settings",
    "deliveries",
    "alerts",
    "vehicles",
    "zones",
    "financial",
    "shifts",
    "reconciliation",
    "productivity",
    "routes",
    "dashboard",
    "integrations",
    "payouts",
    "wallet",
    "notifications",
    "fiscal",
    "currency",
    "customer_collections",
    "customer_refunds",
    "customer_cashbook",
    "financial_requests",
)
ALIASES = (
    "deliveries",
    "shifts",
    "financial",
    "productivity",
    "routes",
    "dashboard",
    "alerts",
    "audit",
    "integrations",
    "users",
    "payouts",
)
PREVIOUS = Path(__file__).parent / "fixtures/api_surface_before_bootstrap.json"
RECONCILIATION = (
    Path(__file__).parent / "fixtures/api_surface_after_reconciliation.json"
)
PAYOUT_SURFACE = (
    Path(__file__).parent / "fixtures/api_surface_after_payout_pagination.json"
)
READINESS_SURFACE = Path(__file__).parent / "fixtures/api_surface_after_readiness.json"
FRAMEWORK_SURFACE = Path(__file__).parent / "fixtures/api_surface_after_framework.json"
EXPECTED = Path(__file__).parent / "fixtures/api_surface_after_delivery_catalog.json"
FRAMEWORK_DELTA = Path(__file__).parent / "fixtures/openapi_framework_delta.json"
FINANCIAL_LOOKUP_DELTA = (
    Path(__file__).parent / "fixtures/financial_request_lookup_delta.json"
)
BACKEND = Path(__file__).resolve().parents[1]


CURRENCY_PATHS = {
    "/api/v1/currency/context",
    "/api/v1/currency/rates",
    "/api/v1/currency/quotes",
    "/api/v1/currency/quotes/{quote_id}",
    "/api/v1/currency/orders/{order_id}/quotes",
    "/api/v1/currency/order-quotes/{quote_id}",
}


def before_whatsapp_schema(application):
    schema = deepcopy(application.openapi())
    delta = json.loads(
        (Path(__file__).parent / "fixtures/whatsapp_diagnostics_delta.json").read_text()
    )
    for path, change in delta["paths"].items():
        assert schema["paths"][path] == change["after"]
        schema["paths"][path] = deepcopy(change["before"])
    for change in delta["schema_fields"]:
        parent = schema
        for name in change["path"][:-1]:
            parent = parent[name]
        key = change["path"][-1]
        assert parent[key] == change["after"]
        parent[key] = deepcopy(change["before"])
    return schema


def before_currency_schema(application):
    schema = before_whatsapp_schema(application)
    lookup_delta = json.loads(FINANCIAL_LOOKUP_DELTA.read_text())
    lookup_paths = {
        path
        for path in schema["paths"]
        if path.startswith("/api/v1/financial-requests/")
    }
    assert lookup_paths == set(lookup_delta["paths"])
    for path, expected in lookup_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    assert lookup_delta["schemas"] == {}
    completed_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/rider_completed_deliveries_delta.json"
        ).read_text()
    )
    for path, expected in completed_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in completed_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    overview_delta = json.loads(
        (Path(__file__).parent / "fixtures/rider_order_overview_delta.json").read_text()
    )
    assert schema["paths"].pop(overview_delta["path"]) == overview_delta["openapi"]
    assert overview_delta["schemas"] == {}
    zone_delta = json.loads(
        (Path(__file__).parent / "fixtures/zone_directory_delta.json").read_text()
    )
    for path, expected in zone_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in zone_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    directory_delta = json.loads(
        (Path(__file__).parent / "fixtures/rider_directory_delta.json").read_text()
    )
    for path, expected in directory_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in directory_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    inventory_delta = json.loads(
        (Path(__file__).parent / "fixtures/vehicle_inventory_delta.json").read_text()
    )
    for path, expected in inventory_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in inventory_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    change_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/vehicle_change_receipts_delta.json"
        ).read_text()
    )
    for path, expected in change_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in change_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    vehicle_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/vehicle_creation_receipts_delta.json"
        ).read_text()
    )
    for path, expected in vehicle_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in vehicle_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    receipt_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/zone_deletion_receipts_delta.json"
        ).read_text()
    )
    for path, expected in receipt_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in receipt_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    metadata_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/zone_metadata_conditional_delta.json"
        ).read_text()
    )
    for path, expected in metadata_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in metadata_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    assert (
        schema["components"]["schemas"]["ZoneResponse"]["properties"].pop(
            "metadata_revision"
        )
        == metadata_delta["zone_response_property"]
    )
    gps_delta = json.loads(
        (Path(__file__).parent / "fixtures/gps_input_integrity_delta.json").read_text()
    )
    for name, change in gps_delta.items():
        assert schema["components"]["schemas"][name] == change["after"]
        schema["components"]["schemas"][name] = deepcopy(change["before"])
    owned_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/rider_order_catalog_page_delta.json"
        ).read_text()
    )
    assert schema["paths"].pop(owned_delta["path"]) == owned_delta["openapi"]
    assert owned_delta["schemas"] == {}
    creation_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/order_creation_receipt_delta.json"
        ).read_text()
    )
    for path, expected in creation_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in creation_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    export_delta = json.loads(
        (Path(__file__).parent / "fixtures/order_catalog_export_delta.json").read_text()
    )
    assert schema["paths"].pop(export_delta["path"]) == export_delta["openapi"]
    assert schema["paths"]["/api/v1/orders/page"] == export_delta["page_after"]
    schema["paths"]["/api/v1/orders/page"] = deepcopy(export_delta["page_before"])
    for name, expected in export_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    order_page_delta = json.loads(
        (Path(__file__).parent / "fixtures/order_catalog_page_delta.json").read_text()
    )
    assert schema["paths"].pop(order_page_delta["path"]) == order_page_delta["openapi"]
    for name, expected in order_page_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    parameters = schema["paths"]["/api/v1/orders"]["get"]["parameters"]
    assert parameters == order_page_delta["legacy_parameters"]["after"]
    schema["paths"]["/api/v1/orders"]["get"]["parameters"] = deepcopy(
        order_page_delta["legacy_parameters"]["before"]
    )
    shift_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/shift_creation_recovery_delta.json"
        ).read_text()
    )
    for path, expected in shift_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    # Delivery 136 adds only this optional header to the existing POST. Pin its
    # exact public shape before comparing all historical fields and hashes.
    assert schema["paths"]["/api/v1/shifts"]["post"].pop("parameters") == [
        {
            "name": "Idempotency-Key",
            "in": "header",
            "required": False,
            "schema": {
                "anyOf": [{"type": "string"}, {"type": "null"}],
                "title": "Idempotency-Key",
            },
        }
    ]
    diagnostic_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/notification_diagnostics_delta.json"
        ).read_text()
    )
    for path, expected in diagnostic_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in diagnostic_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    technical_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/technical_dispatch_resolution_delta.json"
        ).read_text()
    )
    for path, expected in technical_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in technical_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    parameters = schema["paths"]["/api/v1/notifications/terminal-dispatch/review"][
        "get"
    ]["parameters"]
    added = [p for p in parameters if p["name"] == "view"]
    assert added == [technical_delta["list_parameter"]]
    parameters.remove(added[0])
    review_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/terminal_dispatch_review_delta.json"
        ).read_text()
    )
    assert {
        key
        for key in schema["paths"]
        if key.startswith("/api/v1/notifications/terminal-dispatch/")
    } == set(review_delta["paths"])
    for path, expected in review_delta["paths"].items():
        assert schema["paths"].pop(path) == expected
    for name, expected in review_delta["schemas"].items():
        assert schema["components"]["schemas"].pop(name) == expected
    otp_delta = json.loads(
        (Path(__file__).parent / "fixtures/delivery_otp_email_delta.json").read_text()
    )
    assert (
        schema["paths"].pop("/api/v1/orders/{order_id}/delivery-otp/email")
        == otp_delta["openapi"]
    )
    # Review the additive OTP body explicitly; every preexisting field remains
    # covered by the historical OpenAPI hashes and dependency inventories.
    assert schema["paths"]["/api/v1/orders/{order_id}/status"]["patch"].pop(
        "requestBody"
    ) == {
        "content": {
            "application/json": {
                "schema": {
                    "anyOf": [
                        {"$ref": "#/components/schemas/OrderStatusProof"},
                        {"type": "null"},
                    ],
                    "title": "Proof",
                }
            }
        }
    }
    assert schema["components"]["schemas"].pop("OrderStatusProof") == {
        "properties": {
            "otp_code": {
                "anyOf": [{"type": "string", "maxLength": 128}, {"type": "null"}],
                "title": "Otp Code",
            }
        },
        "type": "object",
        "title": "OrderStatusProof",
    }
    for path in (
        "/api/v1/settings/exact/v2",
        "/api/v1/settings/simulate-bonus/exact/v2",
        "/api/v1/deliveries/bonuses/exact",
        "/api/v1/payouts/riders/{rider_id}/balance/exact",
        "/api/v1/zones/tariffs/exact",
        "/api/v1/zones/{zone_id}/tariff/exact",
        "/api/v1/zones/{zone_id}/bonus-factor/exact",
    ):
        del schema["paths"][path]
    for name in (
        "ExactSettingsUpdate",
        "ExactBonusRequest",
        "ZoneTariffInput",
        "ZoneBonusFactorInput",
    ):
        del schema["components"]["schemas"][name]
    del schema["paths"]["/api/v1/riders/audit/records/exact/v2"]
    del schema["paths"]["/api/v1/riders/audit/records/exact"]
    del schema["paths"]["/api/v1/riders/audit/summary/exact"]
    del schema["paths"]["/api/v1/payouts/exact/page"]
    del schema["paths"]["/api/v1/payouts/exact/{payout_id}"]
    del schema["paths"]["/api/v1/financial/transactions/exact/page"]
    del schema["paths"]["/api/v1/financial/transactions/exact/{transaction_id}"]
    del schema["paths"]["/api/v1/financial/riders/me/report"]
    del schema["paths"]["/api/v1/payouts/balance/exact"]
    del schema["paths"]["/api/v1/financial/reports/exact"]
    cashbook_paths = {
        key for key in schema["paths"] if key.startswith("/api/v1/customer-cashbook/")
    }
    assert cashbook_paths == {"/api/v1/customer-cashbook/report"}
    del schema["paths"]["/api/v1/customer-cashbook/report"]
    refund_paths = {
        key for key in schema["paths"] if key.startswith("/api/v1/customer-refunds/")
    }
    assert refund_paths == {
        "/api/v1/customer-refunds/orders/{order_id}",
        "/api/v1/customer-refunds/{refund_id}",
        "/api/v1/customer-refunds/{refund_id}/events",
    }
    for key in refund_paths:
        del schema["paths"][key]
    for name in ("RefundRequestInput", "RefundEventInput"):
        assert schema["components"]["schemas"].pop(name) == json.loads(
            (
                Path(__file__).parent / ("fixtures/openapi_customer_" + name + ".json")
            ).read_text()
        )
    for name in ("CollectionInput", "ReviewInput"):
        assert schema["components"]["schemas"].pop(name) == json.loads(
            (
                Path(__file__).parent / ("fixtures/openapi_customer_" + name + ".json")
            ).read_text()
        )
    found_collections = {
        key
        for key in schema["paths"]
        if key.startswith("/api/v1/customer-collections/")
    }
    assert found_collections == {
        "/api/v1/customer-collections/orders/{order_id}",
        "/api/v1/customer-collections/{collection_id}/review",
        "/api/v1/customer-collections/{collection_id}",
    }
    for key in found_collections:
        del schema["paths"][key]
    assert schema["components"]["schemas"].pop("OrderQuoteInput") == json.loads(
        (Path(__file__).parent / "fixtures/openapi_order_quote_input.json").read_text()
    )
    # Reverse only the reviewed prospective-price input changes. Every previous
    # route, dependency and unrelated schema remains pinned by historical hashes.
    delta = json.loads(
        (Path(__file__).parent / "fixtures/openapi_exact_prices_delta.json").read_text()
    )
    for change in delta:
        parent = schema
        for key in change["path"][:-1]:
            parent = parent[key]
        key = change["path"][-1]
        if "added" in change:
            assert parent.pop(key) == change["added"]
        elif "removed" in change:
            assert key not in parent
            parent[key] = change["removed"]
        else:
            assert parent[key] == change["after"]
            parent[key] = change["before"]
    unit = schema["components"]["schemas"]["PayoutRequestBody"]["properties"].pop(
        "currency"
    )
    assert unit == {
        "const": "USD",
        "enum": ["USD"],
        "type": "string",
        "title": "Currency",
        "default": "USD",
    }
    found = {key for key in schema["paths"] if key.startswith("/api/v1/currency/")}
    assert found == CURRENCY_PATHS
    for key in found:
        del schema["paths"][key]
    for key in ("BcvRateInput", "UsdVesQuoteInput"):
        del schema["components"]["schemas"][key]
    return schema


def surface_before_currency(application):
    current = api_surface(application)
    lookup_delta = json.loads(FINANCIAL_LOOKUP_DELTA.read_text())
    added_lookup = [
        row
        for row in current["routes"]
        if row["path"].startswith("/api/v1/financial-requests/")
    ]
    assert len(added_lookup) == 1
    expected_lookup = deepcopy(lookup_delta["route"])
    expected_lookup["dependency_contract"] = added_lookup[0]["dependency_contract"]
    assert added_lookup == [expected_lookup]

    def expanded(key):
        node = deepcopy(current["dependencies"][key])
        node["dependencies"] = [expanded(child) for child in node["dependencies"]]
        return node

    assert (
        expanded(added_lookup[0]["dependency_contract"]) == lookup_delta["dependency"]
    )
    current["routes"] = [row for row in current["routes"] if row not in added_lookup]
    completed_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/rider_completed_deliveries_delta.json"
        ).read_text()
    )
    added_completed = [
        r for r in current["routes"] if r["path"] in completed_delta["paths"]
    ]
    assert added_completed == completed_delta["routes"]
    for key, expected in completed_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    paths = [r["path"] for r in current["routes"]]
    assert paths.index("/api/v1/deliveries/my/completed") + 1 == paths.index(
        "/api/v1/deliveries/page"
    )
    current["routes"] = [r for r in current["routes"] if r not in added_completed]
    overview_delta = json.loads(
        (Path(__file__).parent / "fixtures/rider_order_overview_delta.json").read_text()
    )
    added_overview = [
        r for r in current["routes"] if r["path"] == overview_delta["path"]
    ]
    assert added_overview == [overview_delta["route"]]
    for key, expected in overview_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    paths = [r["path"] for r in current["routes"]]
    assert paths.index(overview_delta["path"]) + 1 == paths.index(
        "/api/v1/orders/my/page"
    )
    current["routes"] = [r for r in current["routes"] if r not in added_overview]
    zone_delta = json.loads(
        (Path(__file__).parent / "fixtures/zone_directory_delta.json").read_text()
    )
    added_zones = [r for r in current["routes"] if r["path"] in zone_delta["paths"]]
    assert added_zones == zone_delta["routes"]
    for key, expected in zone_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added_zones]
    directory_delta = json.loads(
        (Path(__file__).parent / "fixtures/rider_directory_delta.json").read_text()
    )
    added_directory = [
        r for r in current["routes"] if r["path"] in directory_delta["paths"]
    ]
    assert added_directory == directory_delta["routes"]
    for key, expected in directory_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added_directory]
    inventory_delta = json.loads(
        (Path(__file__).parent / "fixtures/vehicle_inventory_delta.json").read_text()
    )
    added_inventory = [
        r for r in current["routes"] if r["path"] in inventory_delta["paths"]
    ]
    assert added_inventory == inventory_delta["routes"]
    for key, expected in inventory_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added_inventory]
    change_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/vehicle_change_receipts_delta.json"
        ).read_text()
    )
    added_changes = [r for r in current["routes"] if r["path"] in change_delta["paths"]]
    assert added_changes == change_delta["routes"]
    for key, expected in change_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added_changes]
    vehicle_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/vehicle_creation_receipts_delta.json"
        ).read_text()
    )
    added_vehicles = [
        r for r in current["routes"] if r["path"] in vehicle_delta["paths"]
    ]
    assert added_vehicles == vehicle_delta["routes"]
    for key, expected in vehicle_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added_vehicles]
    receipt_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/zone_deletion_receipts_delta.json"
        ).read_text()
    )
    added_receipts = [
        row for row in current["routes"] if row["path"] in receipt_delta["paths"]
    ]
    assert added_receipts == receipt_delta["routes"]
    for key, expected in receipt_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in added_receipts]
    metadata_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/zone_metadata_conditional_delta.json"
        ).read_text()
    )
    added_metadata = [
        row for row in current["routes"] if row["path"] in metadata_delta["paths"]
    ]
    assert added_metadata == metadata_delta["routes"]
    for key, expected in metadata_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in added_metadata]
    owned_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/rider_order_catalog_page_delta.json"
        ).read_text()
    )
    owned = [row for row in current["routes"] if row["path"] == owned_delta["path"]]
    assert owned == [owned_delta["route"]]
    paths = [row["path"] for row in current["routes"]]
    assert paths.index(owned_delta["path"]) < paths.index("/api/v1/orders/page")
    assert paths.index(owned_delta["path"]) < paths.index("/api/v1/orders/{order_id}")
    for key, expected in owned_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in owned]
    creation_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/order_creation_receipt_delta.json"
        ).read_text()
    )
    added_creation = [
        r for r in current["routes"] if r["path"] in creation_delta["paths"]
    ]
    assert added_creation == creation_delta["routes"]
    for key, expected in creation_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added_creation]
    export_delta = json.loads(
        (Path(__file__).parent / "fixtures/order_catalog_export_delta.json").read_text()
    )
    export_routes = [r for r in current["routes"] if r["path"] == export_delta["path"]]
    assert export_routes == [export_delta["route"]]
    for key, expected in export_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    paths = [r["path"] for r in current["routes"]]
    assert paths.index(export_delta["path"]) < paths.index("/api/v1/orders/{order_id}")
    current["routes"] = [r for r in current["routes"] if r not in export_routes]
    # Pin the complete additive contract before comparing historical surfaces.
    order_page_delta = json.loads(
        (Path(__file__).parent / "fixtures/order_catalog_page_delta.json").read_text()
    )
    added = [r for r in current["routes"] if r["path"] == order_page_delta["path"]]
    assert added == [order_page_delta["route"]]
    paths = [r["path"] for r in current["routes"]]
    assert paths.index(order_page_delta["path"]) < paths.index(
        "/api/v1/orders/{order_id}"
    )
    for key, expected in order_page_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [r for r in current["routes"] if r not in added]
    # Delivery 138 aligns this read with the existing staff delivery readers.
    # Review exactly one role addition; preserve every historical schema/hash.
    historical = json.loads(EXPECTED.read_text())
    path = "/api/v1/deliveries/page"
    actual = next(r for r in current["routes"] if r["path"] == path)
    previous = next(r for r in historical["routes"] if r["path"] == path)
    assert {k: v for k, v in actual.items() if k != "dependency_contract"} == {
        k: v for k, v in previous.items() if k != "dependency_contract"
    }
    reviewed = []
    restored = set()

    def review_role(new_key, old_key):
        new = deepcopy(current["dependencies"][new_key])
        old = historical["dependencies"][old_key]
        children = new.pop("dependencies")
        if "roles" in new and new["roles"] != old.get("roles"):
            assert old["roles"] == ["GERENTE", "SUPERADMIN"]
            assert new["roles"] == old["roles"] + ["OPERADOR"]
            reviewed.append(new["call"])
            new["roles"] = old["roles"]
        assert new == {k: v for k, v in old.items() if k != "dependencies"}
        assert len(children) == len(old["dependencies"])
        for a, b in zip(children, old["dependencies"]):
            review_role(a, b)
        restored.add(old_key)

    review_role(actual["dependency_contract"], previous["dependency_contract"])
    assert reviewed == ["app.api.v1.auth.require_role.<locals>.checker"]
    actual["dependency_contract"] = previous["dependency_contract"]
    for key in restored:
        expected = historical["dependencies"][key]
        assert (
            key not in current["dependencies"]
            or current["dependencies"][key] == expected
        )
        current["dependencies"][key] = expected
    shift_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/shift_creation_recovery_delta.json"
        ).read_text()
    )
    added = [row for row in current["routes"] if row["path"] in shift_delta["paths"]]
    assert added == shift_delta["routes"]
    for key, expected in shift_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in added]
    diagnostic_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/notification_diagnostics_delta.json"
        ).read_text()
    )
    added = [
        row for row in current["routes"] if row["path"] in diagnostic_delta["paths"]
    ]
    assert added == diagnostic_delta["routes"]
    for key, expected in diagnostic_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in added]
    technical_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/technical_dispatch_resolution_delta.json"
        ).read_text()
    )
    added = [
        row for row in current["routes"] if row["path"] in technical_delta["paths"]
    ]
    assert added == technical_delta["routes"]
    for key, expected in technical_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in added]
    review_delta = json.loads(
        (
            Path(__file__).parent / "fixtures/terminal_dispatch_review_delta.json"
        ).read_text()
    )
    additions = [
        row
        for row in current["routes"]
        if row["path"].startswith("/api/v1/notifications/terminal-dispatch/")
    ]
    assert additions == review_delta["routes"]
    for key, expected in review_delta["dependencies"].items():
        assert current["dependencies"][key] == expected
    current["routes"] = [row for row in current["routes"] if row not in additions]
    otp_delta = json.loads(
        (Path(__file__).parent / "fixtures/delivery_otp_email_delta.json").read_text()
    )
    added = [
        row
        for row in current["routes"]
        if row["path"] == "/api/v1/orders/{order_id}/delivery-otp/email"
    ]
    assert added == [otp_delta["route"]]
    current["routes"] = [row for row in current["routes"] if row not in added]
    removed = [
        row
        for row in current["routes"]
        if (
            row["path"] in CURRENCY_PATHS
            or (
                row["path"].startswith("/api/v1/customer-collections/")
                or (
                    row["path"].startswith("/api/v1/customer-refunds/")
                    or row["path"].startswith("/api/v1/customer-cashbook/")
                    or row["path"]
                    in (
                        "/api/v1/financial/reports/exact",
                        "/api/v1/financial/riders/me/report",
                        "/api/v1/payouts/balance/exact",
                        "/api/v1/riders/audit/summary/exact",
                        "/api/v1/riders/audit/records/exact",
                        "/api/v1/riders/audit/records/exact/v2",
                        "/api/v1/settings/exact/v2",
                        "/api/v1/settings/simulate-bonus/exact/v2",
                        "/api/v1/deliveries/bonuses/exact",
                        "/api/v1/payouts/riders/{rider_id}/balance/exact",
                        "/api/v1/zones/tariffs/exact",
                        "/api/v1/zones/{zone_id}/tariff/exact",
                        "/api/v1/zones/{zone_id}/bonus-factor/exact",
                        "/api/v1/payouts/exact/page",
                        "/api/v1/payouts/exact/{payout_id}",
                        "/api/v1/financial/transactions/exact/page",
                        "/api/v1/financial/transactions/exact/{transaction_id}",
                    )
                )
            )
        )
    ]
    assert len(removed) == 37
    current["routes"] = [
        row
        for row in current["routes"]
        if row["path"] not in CURRENCY_PATHS
        and not (
            row["path"].startswith("/api/v1/customer-collections/")
            or (
                row["path"].startswith("/api/v1/customer-refunds/")
                or row["path"].startswith("/api/v1/customer-cashbook/")
                or row["path"]
                in (
                    "/api/v1/financial/reports/exact",
                    "/api/v1/financial/riders/me/report",
                    "/api/v1/payouts/balance/exact",
                    "/api/v1/riders/audit/summary/exact",
                    "/api/v1/riders/audit/records/exact",
                    "/api/v1/riders/audit/records/exact/v2",
                    "/api/v1/settings/exact/v2",
                    "/api/v1/settings/simulate-bonus/exact/v2",
                    "/api/v1/deliveries/bonuses/exact",
                    "/api/v1/payouts/riders/{rider_id}/balance/exact",
                    "/api/v1/zones/tariffs/exact",
                    "/api/v1/zones/{zone_id}/tariff/exact",
                    "/api/v1/zones/{zone_id}/bonus-factor/exact",
                    "/api/v1/payouts/exact/page",
                    "/api/v1/payouts/exact/{payout_id}",
                    "/api/v1/financial/transactions/exact/page",
                    "/api/v1/financial/transactions/exact/{transaction_id}",
                )
            )
        )
    ]
    reachable = set()

    def visit(key):
        if key in reachable:
            return
        reachable.add(key)
        for child in current["dependencies"][key]["dependencies"]:
            visit(child)

    for row in current["routes"]:
        if "dependency_contract" in row:
            visit(row["dependency_contract"])
    current["dependencies"] = {
        key: value for key, value in current["dependencies"].items() if key in reachable
    }
    return current


def before_settings_schema(application=app):
    """Remove only the reviewed settings revision contract; pin all other fields."""
    schema = before_currency_schema(application)
    delta = Path(__file__).parent / "fixtures/openapi_bonus_simulation_delta.json"
    for change in json.loads(delta.read_text()):
        path = change["path"]
        assert path[:3] in [
            ["components", "schemas", "BonusSimulationRequest"],
            ["components", "schemas", "BonusSimulationResponse"],
        ] or path == ["paths", "/api/v1/settings/simulate-bonus", "post", "description"]
        parent = schema
        for key in path[:-1]:
            parent = parent[key]
        key = path[-1]
        assert (key in parent) == change["new_present"]
        if change["new_present"]:
            assert parent[key] == change["new"]
        if change["old_present"]:
            parent[key] = change["old"]
        else:
            del parent[key]
    response = schema["components"]["schemas"]["PlatformSettingsResponse"]
    assert response["properties"].pop("revision") == {
        "type": "string",
        "title": "Revision",
    }
    assert response.pop("required") == ["revision"]
    update = schema["components"]["schemas"]["PlatformSettingsUpdate"]
    assert update.pop("additionalProperties") is False
    for path in ("/api/v1/settings", "/api/v1/settings/"):
        for method in ("patch", "put"):
            assert schema["paths"][path][method].pop("parameters") == [
                {
                    "name": "if-match",
                    "in": "header",
                    "required": False,
                    "schema": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                        "title": "If-Match",
                    },
                }
            ]
    return schema


def surface_before_settings(application=app):
    current = surface_before_currency(application)
    canonical = json.dumps(
        before_settings_schema(application),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    current["openapi_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
    return current


def before_delivery_catalog_schema():
    schema = before_settings_schema()
    operation = schema["paths"].pop("/api/v1/deliveries/page")
    assert set(operation) == {"get"}
    assert schema["components"]["schemas"].pop("DeliveryStatus")["enum"] == [
        "PENDIENTE",
        "INICIADA",
        "EN_PICKUP",
        "EN_ROUTE",
        "EN_DESTINO",
        "COMPLETADA",
        "FALLIDA",
        "CANCELADA",
    ]
    return schema


def historical_surface():
    current = surface_before_currency(app)
    current["routes"] = [
        row for row in current["routes"] if row["path"] != "/api/v1/deliveries/page"
    ]
    reachable = set()

    def visit(key):
        if key in reachable:
            return
        reachable.add(key)
        for child in current["dependencies"][key]["dependencies"]:
            visit(child)

    for row in current["routes"]:
        if "dependency_contract" in row:
            visit(row["dependency_contract"])
    current["dependencies"] = {
        key: value for key, value in current["dependencies"].items() if key in reachable
    }
    canonical = json.dumps(
        before_delivery_catalog_schema(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    current["openapi_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
    return current


def test_owned_order_catalog_addition_is_exact_and_owner_role_only():
    delta = json.loads(
        (
            Path(__file__).parent / "fixtures/rider_order_catalog_page_delta.json"
        ).read_text()
    )
    assert delta["path"] == "/api/v1/orders/my/page"
    assert delta["route"]["methods"] == ["GET"]
    assert set(delta["openapi"]) == {"get"}
    assert [p["name"] for p in delta["openapi"]["get"]["parameters"]] == [
        "status",
        "search",
        "limit",
        "offset",
    ]
    assert [v["roles"] for v in delta["dependencies"].values() if "roles" in v] == [
        ["REPARTIDOR"]
    ]
    # The additive route is checked exactly; the complete historical inventory
    # and OpenAPI hash remain pinned, rather than accepting a new global snapshot.
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


def test_delivery_catalog_preserves_every_previous_route_dependency_and_schema():
    assert historical_surface() == json.loads(FRAMEWORK_SURFACE.read_text())
    routes = api_surface(app)["routes"]
    paths = [row["path"] for row in routes]
    assert paths.index("/api/v1/deliveries/page") < paths.index(
        "/api/v1/deliveries/{delivery_id}"
    )


def before_framework_schema():
    schema = before_delivery_catalog_schema()
    for pointer, before, after in json.loads(FRAMEWORK_DELTA.read_text()):
        keys = pointer.lstrip("/").split("/")
        parent = schema
        for key in keys[:-1]:
            parent = parent[key]
        key = keys[-1]
        if after is None:
            assert key not in parent
        else:
            assert parent[key] == after
        if before is None:
            del parent[key]
        else:
            parent[key] = before
    return schema


def test_framework_changes_only_the_reviewed_schema_fields():
    previous = json.loads(READINESS_SURFACE.read_text())
    current = historical_surface()
    assert current["routes"] == previous["routes"]
    assert current["dependencies"] == previous["dependencies"]
    canonical = json.dumps(
        before_framework_schema(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    assert hashlib.sha256(canonical.encode()).hexdigest() == previous["openapi_sha256"]


def before_readiness_schema():
    schema = before_framework_schema()
    response = schema["paths"]["/health/ready"]["get"]["responses"].pop("503")
    assert response == {"description": "Database or Redis unavailable"}
    return schema


def test_readiness_only_adds_the_explicit_unavailable_response():
    previous = json.loads(PAYOUT_SURFACE.read_text())
    current = historical_surface()
    assert current["routes"] == previous["routes"]
    assert current["dependencies"] == previous["dependencies"]
    canonical = json.dumps(
        before_readiness_schema(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    assert hashlib.sha256(canonical.encode()).hexdigest() == previous["openapi_sha256"]


@pytest.mark.parametrize("name", MODULES)
def test_public_module_is_the_actual_imported_module(name):
    package = importlib.import_module("app.api.v1")
    canonical = importlib.import_module("app.api.v1." + name)
    exported = getattr(package, name)
    assert isinstance(exported, ModuleType)
    assert exported is canonical
    assert exported.__name__ == "app.api.v1." + name
    assert exported.__spec__ is not None
    assert isinstance(exported.router, APIRouter) and exported.router.routes


@pytest.mark.parametrize("name", ALIASES)
def test_compatibility_router_is_the_canonical_object(name):
    module = importlib.import_module("app.api.v1." + name)
    compatibility = importlib.import_module("app.api.v1.routers_combined")
    assert getattr(compatibility, name + "_router") is module.router


def test_exact_route_order_auth_dependencies_and_openapi_are_preserved():
    expected = json.loads(EXPECTED.read_text())
    assert len(expected["routes"]) == 204
    assert surface_before_settings() == expected


def test_reconciliation_addition_preserves_all_preexisting_routes_and_openapi():
    previous = json.loads(PREVIOUS.read_text())
    current = historical_surface()
    prefix = "/api/v1/reconciliation"
    assert [
        row
        for row in current["routes"]
        if not row["path"].startswith(prefix) and row["path"] != "/api/v1/payouts/page"
    ] == previous["routes"]
    assert all(
        current["dependencies"].get(key) == value
        for key, value in previous["dependencies"].items()
    )
    schema = before_readiness_schema()
    del schema["paths"]["/api/v1/payouts/page"]
    new_paths = {
        prefix + path
        for path in (
            "/wallet/{rider_id}",
            "/wallet/{rider_id}/sync",
            "/batch/daily",
            "/fix-all-discrepancies",
            "/audit/ledger-integrity",
        )
    }
    assert {path for path in schema["paths"] if path.startswith(prefix)} == new_paths
    for path in new_paths:
        del schema["paths"][path]
    for name in (
        "IntegrityIssue",
        "LedgerIntegrity",
        "CachePreview",
        "CacheSyncRequest",
        "CacheSyncResult",
        "CachePreviewPage",
        "LedgerAuditItem",
        "LedgerAuditPage",
        "RiderStatus",
    ):
        del schema["components"]["schemas"][name]
    canonical = json.dumps(
        schema, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    assert hashlib.sha256(canonical.encode()).hexdigest() == previous["openapi_sha256"]


def test_payout_pagination_preserves_existing_routes_dependencies_and_openapi():
    previous = json.loads(RECONCILIATION.read_text())
    current = historical_surface()
    path = "/api/v1/payouts/page"
    added = [row for row in current["routes"] if row["path"] == path]
    assert len(added) == 1 and added[0]["methods"] == ["GET"]
    assert [row for row in current["routes"] if row["path"] != path] == previous[
        "routes"
    ]
    assert all(
        current["dependencies"].get(key) == value
        for key, value in previous["dependencies"].items()
    )
    paths = [row["path"] for row in current["routes"]]
    assert paths.index(path) < paths.index("/api/v1/payouts/{payout_id}")
    schema = before_readiness_schema()
    del schema["paths"][path]
    canonical = json.dumps(
        schema, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    assert hashlib.sha256(canonical.encode()).hexdigest() == previous["openapi_sha256"]


def test_two_factories_have_identical_surfaces_without_duplicate_registration():
    first, second = create_app(), create_app()
    expected = json.loads(EXPECTED.read_text())
    assert surface_before_settings(first) == surface_before_settings(second) == expected
    # A separate factory must not mutate the module routers used by the first.
    assert first is not second


def test_compatibility_has_no_business_handlers_or_old_fallback_schemas():
    module = importlib.import_module("app.api.v1.routers_combined")
    assert set(module.__all__) == {name + "_router" for name in ALIASES}
    for name in (
        "start_delivery",
        "complete_delivery",
        "request_payout",
        "get_available_balance",
        "list_payouts",
        "list_deliveries",
        "get_audit_logs",
        "DeliveryProof",
        "PayoutRequestSchema",
        "checkin",
        "checkout",
        "_ensure_rider_scope",
    ):
        assert not hasattr(module, name)


def test_factory_does_not_open_database_connections_or_create_schema(monkeypatch):
    from app.main import engine, Base

    def forbidden(*args, **kwargs):
        raise AssertionError("Application composition attempted schema/data IO")

    monkeypatch.setattr(type(engine), "connect", forbidden)
    monkeypatch.setattr(type(engine), "begin", forbidden)
    monkeypatch.setattr(Base.metadata, "create_all", forbidden)
    assert surface_before_settings(create_app()) == json.loads(EXPECTED.read_text())


# Faults run in fresh interpreters: no reload of live modules, auth globals or
# sockets from the normal test app. Only class/module names leave the subprocess.
PROBE = r"""
import importlib, importlib.abc, importlib.util, json, sys
from fastapi import APIRouter
target, kind = sys.argv[1:]
fault_seen = False
class InvalidModule(importlib.abc.Loader):
    def create_module(self, spec): return None
    def exec_module(self, module):
        if kind == "empty_router": module.router = APIRouter()
        elif kind == "null_router": module.router = None
class Fault(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        global fault_seen
        if fullname != "app.api.v1." + globals()["target"]: return None
        fault_seen = True
        if kind == "missing":
            raise ModuleNotFoundError("required API unavailable", name=fullname)
        if kind == "transitive":
            raise ModuleNotFoundError("required vendor dependency unavailable", name="unavailable_vendor_dependency")
        if kind == "import_error": raise ImportError("required API initialization failed")
        return importlib.util.spec_from_loader(fullname, InvalidModule())
sys.meta_path.insert(0, Fault())
try:
    module = importlib.import_module("app.main")
except Exception as error:
    print(json.dumps({"initialized": False, "error": type(error).__name__, "missing": getattr(error, "name", None), "main_cached": "app.main" in sys.modules, "fault_seen": fault_seen}))
else:
    print(json.dumps({"initialized": True, "routes": len(module.app.routes)}))
"""


def probe(name, kind):
    result = subprocess.run(
        [sys.executable, "-c", PROBE, name, kind],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout.strip().splitlines()[-1])
    assert data["initialized"] is False, (name, kind, data)
    assert data["main_cached"] is False
    assert data["fault_seen"] is True
    return data


@pytest.mark.parametrize("name", MODULES)
def test_missing_required_api_never_publishes_a_partial_application(name):
    data = probe(name, "missing")
    # Python's from-list import may wrap a missing submodule in ImportError.
    # The injected fault must be reached and the application must remain absent.
    assert data["error"] in ("ModuleNotFoundError", "ImportError")
    assert data["missing"] in ("app.api.v1." + name, "app.api.v1")


@pytest.mark.parametrize("name", ("payouts", "tracking", "notifications", "fiscal"))
@pytest.mark.parametrize("kind", ("transitive", "import_error"))
def test_initialization_failure_is_not_swallowed_as_an_optional_feature(name, kind):
    data = probe(name, kind)
    assert data["error"] == (
        "ModuleNotFoundError" if kind == "transitive" else "ImportError"
    )
    if kind == "transitive":
        assert data["missing"] == "unavailable_vendor_dependency"


@pytest.mark.parametrize("name", ("payouts", "tracking", "notifications", "fiscal"))
@pytest.mark.parametrize("kind", ("no_router", "empty_router", "null_router"))
def test_invalid_required_router_cannot_silently_remove_a_feature(name, kind):
    data = probe(name, kind)
    assert data["error"] == "RuntimeError"


def test_zone_metadata_addition_is_exact_and_preserves_the_historical_surface():
    delta = json.loads(
        (
            Path(__file__).parent / "fixtures/zone_metadata_conditional_delta.json"
        ).read_text()
    )
    assert set(delta["paths"]) == {"/api/v1/zones/{zone_id}/metadata"}
    operations = delta["paths"]["/api/v1/zones/{zone_id}/metadata"]
    assert set(operations) == {"get", "patch", "delete"}
    assert [r["methods"] for r in delta["routes"]] == [["GET"], ["PATCH"], ["DELETE"]]
    for row in delta["routes"]:
        checker = delta["dependencies"][row["dependency_contract"]]
        roles = [
            delta["dependencies"][key]["roles"]
            for key in checker["dependencies"]
            if "roles" in delta["dependencies"][key]
        ]
        assert (
            roles == [["SUPERADMIN", "GERENTE", "OPERADOR"]]
            if row["methods"] == ["GET"]
            else roles == [["SUPERADMIN", "GERENTE"]]
        )
    fields = delta["schemas"]["ZoneMetadataUpdate"]["properties"]
    assert set(fields) == {
        "name",
        "code",
        "description",
        "estimated_time_min",
        "is_active",
        "is_priority",
        "color_hex",
        "center_lat",
        "center_lng",
    }
    assert delta["schemas"]["ZoneMetadataUpdate"]["additionalProperties"] is False
    for method in ["patch", "delete"]:
        headers = [p for p in operations[method]["parameters"] if p["in"] == "header"]
        assert [p["name"] for p in headers] == ["If-Match"]
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


def test_deletion_receipts_only_add_the_explicit_owner_scoped_contract():
    delta = json.loads(
        (
            Path(__file__).parent / "fixtures/zone_deletion_receipts_delta.json"
        ).read_text()
    )
    assert set(delta["paths"]) == {
        "/api/v1/zones/{zone_id}/deletion-requests/{request_key}",
        "/api/v1/zones/deletion-requests/{request_key}",
    }
    assert [row["methods"] for row in delta["routes"]] == [["POST"], ["GET"]]
    assert all(
        value["roles"] == ["SUPERADMIN", "GERENTE"]
        for value in delta["dependencies"].values()
        if "roles" in value
    )
    assert set(delta["schemas"]) == {
        "ZoneDeletionResult",
        "ZoneDeletionReceiptResponse",
    }
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


def test_vehicle_creation_only_adds_two_management_routes_and_original_schemas():
    delta = json.loads(
        (
            Path(__file__).parent / "fixtures/vehicle_creation_receipts_delta.json"
        ).read_text()
    )
    assert set(delta["paths"]) == {
        "/api/v1/vehicles/creation",
        "/api/v1/vehicles/creation/{request_key}",
    }
    assert [r["methods"] for r in delta["routes"]] == [["POST"], ["GET"]]
    definitions = api_surface(app)["dependencies"]
    for row in delta["routes"]:
        checker = definitions[row["dependency_contract"]]
        assert [
            definitions[k]["roles"]
            for k in checker["dependencies"]
            if "roles" in definitions[k]
        ] == [["SUPERADMIN", "GERENTE"]]
    assert set(delta["schemas"]) == {"VehicleCreationPayload", "VehicleCreationReceipt"}
    assert delta["schemas"]["VehicleCreationPayload"]["additionalProperties"] is False
    assert (
        delta["schemas"]["VehicleCreationReceipt"]["properties"][
            "current_state_verified"
        ]["const"]
        is False
    )
    headers = [
        p
        for p in delta["paths"]["/api/v1/vehicles/creation"]["post"]["parameters"]
        if p["in"] == "header"
    ]
    assert headers[0]["name"] == "Idempotency-Key" and headers[0]["required"] is True
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


def test_vehicle_changes_only_add_owner_scoped_administrative_receipts():
    delta = json.loads(
        (
            Path(__file__).parent / "fixtures/vehicle_change_receipts_delta.json"
        ).read_text()
    )
    assert set(delta["paths"]) == {
        "/api/v1/vehicles/{vehicle_id}/changes",
        "/api/v1/vehicles/changes/{request_key}",
    }
    assert [r["methods"] for r in delta["routes"]] == [["POST"], ["GET"]]
    definitions = api_surface(app)["dependencies"]
    for row in delta["routes"]:
        checker = definitions[row["dependency_contract"]]
        assert [
            definitions[k]["roles"]
            for k in checker["dependencies"]
            if "roles" in definitions[k]
        ] == [["SUPERADMIN", "GERENTE"]]
    patch = delta["schemas"]["VehicleAdministrativePatch"]
    assert patch["additionalProperties"] is False
    assert set(patch["properties"]) == {
        "model",
        "color",
        "year",
        "insurance_expiry",
        "notes",
    }
    assert (
        delta["schemas"]["VehicleChangeReceipt"]["properties"][
            "current_state_verified"
        ]["const"]
        is False
    )
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


def test_inventory_is_an_exact_additive_management_read():
    from app.main import app

    schema = app.openapi()
    delta = json.loads(
        (Path(__file__).parent / "fixtures/vehicle_inventory_delta.json").read_text()
    )
    assert set(delta["paths"]) == {"/api/v1/vehicles/inventory"}
    assert set(delta["paths"]["/api/v1/vehicles/inventory"]) == {"get"}
    assert len(delta["schemas"]) == 4
    assert before_currency_schema(app)
    assert surface_before_currency(app)


def test_rider_directory_only_adds_a_minimal_management_read():
    from app.main import app

    delta = json.loads(
        (Path(__file__).parent / "fixtures/rider_directory_delta.json").read_text()
    )
    assert set(delta["paths"]) == {"/api/v1/riders/directory"}
    assert len(delta["schemas"]) == 4
    assert set(delta["paths"]["/api/v1/riders/directory"]) == {"get"}
    assert before_currency_schema(app)
    assert surface_before_currency(app)


def test_rider_order_overview_only_adds_one_owner_scoped_read():
    delta = json.loads(
        (Path(__file__).parent / "fixtures/rider_order_overview_delta.json").read_text()
    )
    assert delta["path"] == "/api/v1/orders/my/overview"
    assert delta["route"]["methods"] == ["GET"]
    assert delta["route"]["name"] == "my_order_overview"
    assert set(delta["openapi"]) == {"get"}
    operation = delta["openapi"]["get"]
    assert "parameters" not in operation and "requestBody" not in operation
    assert operation["security"] == [{"OAuth2PasswordBearer": []}]
    assert [
        node["roles"] for node in delta["dependencies"].values() if "roles" in node
    ] == [["REPARTIDOR"]]
    assert delta["schemas"] == {}
    # Historical routes, dependencies, schemas and hashes remain pinned verbatim.
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


@pytest.mark.parametrize(
    "field,value", [("security", []), ("parameters", []), ("operationId", "unexpected")]
)
def test_overview_addition_contract_rejects_unreviewed_schema_drift(field, value):
    application = create_app()
    schema = deepcopy(application.openapi())
    schema["paths"]["/api/v1/orders/my/overview"]["get"][field] = value
    application.openapi_schema = schema
    with pytest.raises(AssertionError):
        before_currency_schema(application)


def test_completed_history_addition_is_exact_and_owner_scoped():
    delta = json.loads(
        (
            Path(__file__).parent / "fixtures/rider_completed_deliveries_delta.json"
        ).read_text()
    )
    assert set(delta["paths"]) == {"/api/v1/deliveries/my/completed"}
    assert len(delta["routes"]) == 1 and delta["routes"][0]["methods"] == ["GET"]
    operation = delta["paths"]["/api/v1/deliveries/my/completed"]["get"]
    assert operation["security"] == [{"OAuth2PasswordBearer": []}]
    assert [p["name"] for p in operation["parameters"]] == ["limit", "offset"]
    assert [d["roles"] for d in delta["dependencies"].values() if "roles" in d] == [
        ["REPARTIDOR"]
    ]
    assert set(delta["schemas"]) == {"RiderCompletedDelivery", "RiderCompletedPage"}
    fields = delta["schemas"]["RiderCompletedDelivery"]["properties"]
    assert set(fields) == {
        "id",
        "order_id",
        "rider_id",
        "status",
        "customer_name",
        "external_id",
        "completed_at",
    }
    assert all(s["additionalProperties"] is False for s in delta["schemas"].values())
    assert surface_before_settings() == json.loads(EXPECTED.read_text())


@pytest.mark.parametrize(
    "field,value", [("security", []), ("parameters", []), ("operationId", "unexpected")]
)
def test_completed_history_contract_rejects_schema_drift(field, value):
    application = create_app()
    schema = deepcopy(application.openapi())
    schema["paths"]["/api/v1/deliveries/my/completed"]["get"][field] = value
    application.openapi_schema = schema
    with pytest.raises(AssertionError):
        before_currency_schema(application)



@pytest.mark.parametrize(
    "fault", ["implicit_channel", "required_query", "credential_field", "validation"]
)
def test_whatsapp_addition_preserves_all_other_public_contracts(fault):
    application = create_app()
    schema = deepcopy(application.openapi())
    operation = schema["paths"]["/api/v1/notifications/providers/diagnostics"]["get"]
    if fault == "implicit_channel":
        schema["components"]["schemas"]["NotificationChannel"]["enum"].append("OTHER")
    if fault == "required_query":
        operation["parameters"][0]["required"] = True
    if fault == "credential_field":
        operation["private_token"] = "PRIVATE"
    if fault == "validation":
        operation["responses"].pop("422")
    application.openapi_schema = schema
    with pytest.raises(AssertionError):
        before_whatsapp_schema(application)
