"""The HTTP API. For now it serves only the health endpoint."""

from typing import Literal

from fastapi import FastAPI, Response, status
from pydantic import BaseModel

from revi import db
from revi.config import Settings


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["reachable", "unreachable"]


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="REVI", docs_url=None, redoc_url=None)

    @app.get("/healthz")
    def healthz(response: Response) -> Health:  # pyright: ignore[reportUnusedFunction]
        if db.is_reachable(settings.database_url):
            return Health(status="ok", database="reachable")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(status="degraded", database="unreachable")

    return app
