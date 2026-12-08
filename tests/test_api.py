"""The API's health endpoint, which the uptime monitor watches."""

from fastapi.testclient import TestClient
from pydantic import SecretStr

from revi.api import create_app
from revi.config import Settings


def client_for(database_url: str) -> TestClient:
    settings = Settings(env="development", database_url=SecretStr(database_url))
    return TestClient(create_app(settings))


def test_health_reports_a_reachable_database(database_url: str) -> None:
    response = client_for(database_url).get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "reachable"}


def test_health_reports_an_unreachable_database() -> None:
    response = client_for("postgresql://revi:revi@127.0.0.1:1/revi").get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unreachable"}
