"""System endpoints (no database required)."""
from app.core.config import settings


async def test_root_returns_service_metadata_and_disclaimer(client):
    response = await client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == settings.app_name
    assert payload["version"] == settings.app_version
    assert "disclaimer" in payload
    assert "not a medical diagnosis" in payload["disclaimer"].lower()


async def test_openapi_document_is_served(client):
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == settings.app_name
    # the disclaimer is part of the published API description
    assert "not a medical diagnosis" in schema["info"]["description"].lower()


async def test_health_endpoint_reports_database_state(client):
    response = await client.get(f"{settings.api_prefix}/health")
    payload = response.json()
    assert {"status", "database", "service", "version"} <= payload.keys()

    if payload["database"] == "up":
        assert response.status_code == 200
        assert payload["status"] == "ok"
    else:  # MongoDB intentionally unavailable
        assert response.status_code == 503
        assert payload["status"] == "degraded"
