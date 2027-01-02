"""Self preferences and immutable WhatsApp receipts use the real HTTP contracts."""

import json
from uuid import uuid4
import pytest
from sqlalchemy import select, update

from tests.test_delivery_financial_postgresql import payment_db  # noqa: F401
from tests.test_terminal_external_postgresql import headers
from app.models.user import User, UserRole
from app.models.notification import NotificationLog, NotificationPreference, NotificationChannel as Channel, OmnichannelStatus as Status


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [UserRole.REPARTIDOR, UserRole.CLIENTE, UserRole.OPERADOR])
async def test_self_whatsapp_opt_in_and_revocation_are_persisted(payment_db, role):
    client, sessions, ids = payment_db
    actor = "owner" if role == UserRole.REPARTIDOR else "staff"
    async with sessions() as db:
        await db.execute(update(User).where(User.id==ids[actor]).values(role=role))
        await db.commit()
    change={"preferences":[{"event_code":"whatsapp_notice","channel":"WHATSAPP","enabled":True}]}
    assert client.put("/api/v1/notifications/preferences",json=change).status_code==401
    response=client.put("/api/v1/notifications/preferences",headers=headers(ids, actor),json=change)
    assert response.status_code==200 and response.json()["updated"]==1, response.text
    async with sessions() as db:
        value=await db.scalar(select(NotificationPreference.enabled).where(
            NotificationPreference.user_id==ids[actor],
            NotificationPreference.event_code=="whatsapp_notice",
            NotificationPreference.channel==Channel.WHATSAPP))
        assert value is True
    change["preferences"][0]["enabled"]=False
    assert client.put("/api/v1/notifications/preferences",headers=headers(ids, actor),json=change).status_code==200
    async with sessions() as db:
        assert await db.scalar(select(NotificationPreference.enabled).where(
            NotificationPreference.user_id==ids[actor],
            NotificationPreference.event_code=="whatsapp_notice",
            NotificationPreference.channel==Channel.WHATSAPP)) is False



@pytest.mark.asyncio
async def test_private_uncertainty_projection_and_receipt_history_are_preserved(payment_db):
    client, sessions, ids = payment_db
    identity=uuid4()
    async with sessions() as db:
        db.add(NotificationLog(id=identity,user_id=ids["staff"],channel=Channel.WHATSAPP,
            template_code="whatsapp_notice",status=Status.PENDIENTE,title="Notice",body="Private notice",
            retry_count=1,payload_json=json.dumps({"_meta_whatsapp_dispatch":{"state":"uncertain","attempt_id":str(uuid4())}})))
        await db.commit()
    response=client.get("/api/v1/notifications/inbox?include_all_channels=true",headers=headers(ids))
    assert response.status_code==200
    row=next(row for row in response.json()["items"] if row["id"]==str(identity))
    assert row["acceptance_state"]=="uncertain" and row["provider_reference"] is None
    assert "_meta_whatsapp_dispatch" not in response.text
    assert client.delete("/api/v1/notifications/"+str(identity),headers=headers(ids)).status_code==409
    assert client.patch("/api/v1/notifications/"+str(identity)+"/read",headers=headers(ids)).status_code==409
    async with sessions() as db:
        assert await db.get(NotificationLog,identity) is not None



@pytest.mark.asyncio
async def test_management_can_request_four_local_diagnostics_without_provider_io(payment_db, monkeypatch):
    from app.services.omnichannel_service import OmnichannelNotificationService as Service
    from unittest.mock import AsyncMock
    client, _, ids = payment_db
    provider = AsyncMock(side_effect=AssertionError("Diagnostics must not send"))
    monkeypatch.setattr(Service, "dispatch_whatsapp", provider)
    response = client.get("/api/v1/notifications/providers/diagnostics?include_whatsapp=true", headers=headers(ids))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert len(response.json()["providers"]) == 4
    assert response.json()["external_delivery_verified"] is False
    assert next(p for p in response.json()["providers"] if p["channel"]=="WHATSAPP")["provider"] == "META"
    provider.assert_not_awaited()



@pytest.mark.asyncio
async def test_whatsapp_preference_does_not_bypass_missing_rider_profile(payment_db):
    client, sessions, ids = payment_db
    async with sessions() as db:
        await db.execute(update(User).where(User.id==ids["staff"]).values(role=UserRole.REPARTIDOR))
        await db.commit()
    response=client.put("/api/v1/notifications/preferences", headers=headers(ids),
                        json={"preferences":[{"event_code":"whatsapp_notice","channel":"WHATSAPP","enabled":True}]})
    assert response.status_code==403
    async with sessions() as db:
        assert await db.scalar(select(NotificationPreference.id).where(
            NotificationPreference.user_id==ids["staff"],
            NotificationPreference.channel==Channel.WHATSAPP)) is None
