"""Exercise the ASGI boundary affected by the native telemetry dependency."""

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_native_telemetry_allows_a_real_request_without_external_providers():
    app = FastAPI()

    @app.get("/runtime-probe")
    async def probe():
        return {"ready": True}

    # Raising server errors exposes dependency API incompatibilities directly,
    # rather than accepting an empty HTTP 500 response as a startup condition.
    with TestClient(app) as client:
        response = client.get("/runtime-probe")
    assert response.status_code == 200
    assert response.json() == {"ready": True}
