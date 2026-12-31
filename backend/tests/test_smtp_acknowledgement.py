"""Keep SMTP DATA acknowledgement independent of QUIT/transport cleanup."""

import asyncio

import pytest

from tests.test_password_recovery_email import smtp  # noqa: F401
from tests.test_password_recovery_smtp import local_smtp  # noqa: F401
from app.core import email_service as mail
from app.core.config import settings


async def send():
    return await mail.send_smtp_email("recipient@example.com", "Notice", "<p>Body</p>", "Body")


async def test_quit_failure_preserves_acceptance_and_hides_private_details(smtp, caplog):
    smtp.smtp_client.quit.side_effect = RuntimeError("private-recipient secret-value")
    assert await send()
    smtp.smtp_client.close.assert_called_once()
    assert "private-recipient" not in caplog.text and "secret-value" not in caplog.text


async def test_quit_timeout_preserves_acceptance_within_existing_budget(smtp, monkeypatch):
    stopped = asyncio.Event()
    async def wait():
        try:
            await asyncio.Future()
        finally:
            stopped.set()
    smtp.smtp_client.quit.side_effect = wait
    monkeypatch.setattr(settings, "SMTP_TIMEOUT_SECONDS", 0.02)
    assert await send()
    assert stopped.is_set()
    smtp.smtp_client.close.assert_called_once()


@pytest.mark.parametrize("accepted", [True, False])
async def test_close_failure_neither_erases_acceptance_nor_creates_it(smtp, accepted, caplog):
    smtp.return_value = ({}, "accepted") if accepted else ({"private@example.com": object()}, "refused")
    smtp.smtp_client.close.side_effect = RuntimeError("private-recipient secret-value")
    assert await send() is accepted
    assert "private-recipient" not in caplog.text and "secret-value" not in caplog.text


@pytest.mark.parametrize("result", [None, [], ({},), (None, "ok"), ({}, None), ([], "ok")])
async def test_malformed_smtp_result_never_claims_acceptance(smtp, result):
    smtp.return_value = result
    assert not await send()
    smtp.smtp_client.close.assert_called_once()


async def test_close_failure_preserves_original_cancellation(smtp, caplog):
    smtp.side_effect = asyncio.CancelledError()
    smtp.smtp_client.close.side_effect = RuntimeError("private-cleanup-value")
    with pytest.raises(asyncio.CancelledError):
        await send()
    smtp.smtp_client.close.assert_called_once()
    assert "private-cleanup-value" not in caplog.text


async def test_cancellation_after_data_acknowledgement_still_propagates(smtp):
    smtp.smtp_client.quit.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await send()
    smtp.smtp_client.close.assert_called_once()


@pytest.mark.parametrize("implicit", [False, True])
async def test_real_authenticated_tls_data_ack_survives_quit_failure(local_smtp, monkeypatch, implicit):
    async with local_smtp(implicit=implicit) as (commands, credentials, messages, _):
        async def broken_quit(self, *args, **kwargs):
            raise RuntimeError("private-quit-transcript")
        monkeypatch.setattr(mail.aiosmtplib.SMTP, "quit", broken_quit)
        assert await send()
        assert len(messages) == 1 and credentials
        assert messages[0]["Subject"] == "Notice"
        assert all(encrypted for verb, encrypted in commands if verb in ("AUTH", "MAIL", "RCPT", "DATA"))
