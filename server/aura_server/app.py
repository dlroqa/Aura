"""FastAPI application factory."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .auth import BearerAuthMiddleware, Device, TokenStore
from .config import Settings

API_VERSION = 1


class Features(BaseModel):
    """What this server build actually implements. Clients must hide anything that is False."""

    text_conversation: bool = False
    voice: bool = False
    duplex: bool = False
    memory: bool = False


class SessionInfo(BaseModel):
    """Who the presented token belongs to. Lets a client verify pairing without side effects."""

    device_id: str
    device_name: str


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["aura-server"] = "aura-server"
    version: str
    api_version: int
    features: Features


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Aura", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    # Starlette: the last-added middleware is the outermost. Auth is added first so CORS wraps it and
    # 401 responses still carry CORS headers for allowed origins (the client can read the status).
    app.add_middleware(BearerAuthMiddleware, store=TokenStore(settings.tokens_file))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET"],
        allow_headers=["Authorization"],
        allow_credentials=False,  # bearer header, not cookies
    )

    @app.get("/api/health", response_model=Health)
    def health() -> Health:
        return Health(version=__version__, api_version=API_VERSION, features=Features())

    @app.get("/api/session", response_model=SessionInfo)
    def session(request: Request) -> SessionInfo:
        device: Device = request.scope["state"]["device"]
        return SessionInfo(device_id=device.id, device_name=device.name)

    if settings.web_dist is not None and (settings.web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=settings.web_dist, html=True), name="web")

    return app
