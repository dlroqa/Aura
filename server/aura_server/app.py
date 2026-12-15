"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .access import ACCESS_CONTEXT_HEADER, AccessClass, api_route, check_routes
from .auth import BearerAuthMiddleware, Device, TokenStore
from .config import Settings
from .inference import providers
from .storage import AsyncDatabase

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

    # ADR-0011 §2: provider profiles are validated at start-up (key-file mode, URL rules); any
    # violation raises here. Loaded keys are registered with the log redaction filter.
    provider_registry = providers.load(settings.providers_file)
    providers.install_secret_redaction()

    # ADR-0013: open, verify and migrate the database before serving anything. Any failure (wrong
    # pragmas, damaged file, schema newer than this build) raises here and start-up stops.
    database: AsyncDatabase | None = None
    if settings.database_file is not None:
        database = AsyncDatabase(settings.database_file)
        try:
            database.open_sync()
        except BaseException:
            database.close()
            raise

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if database is not None:
                database.close()

    app = FastAPI(
        title="Aura",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.database = database
    app.state.providers = provider_registry
    # Starlette: the last-added middleware is the outermost. Auth is added first so CORS wraps it and
    # 401 responses still carry CORS headers for allowed origins (the client can read the status).
    app.add_middleware(
        BearerAuthMiddleware, store=TokenStore(settings.tokens_file), routes=lambda: app.router.routes
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET"],
        allow_headers=["Authorization", ACCESS_CONTEXT_HEADER],
        allow_credentials=False,  # bearer header, not cookies
    )

    # Every /api route declares its access class (ADR-0010). PUBLIC is the explicit allow-list:
    # /api/health returns only service name, version, API version and feature flags.
    @api_route(app, "/api/health", AccessClass.PUBLIC, response_model=Health)
    def health() -> Health:
        return Health(version=__version__, api_version=API_VERSION, features=Features())

    @api_route(app, "/api/session", AccessClass.GENERAL, response_model=SessionInfo)
    def session(request: Request) -> SessionInfo:
        device: Device = request.scope["state"]["device"]
        return SessionInfo(device_id=device.id, device_name=device.name)

    check_routes(app.router.routes)  # fail at start-up if any /api route is unclassified

    if settings.web_dist is not None and (settings.web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=settings.web_dist, html=True), name="web")

    return app
