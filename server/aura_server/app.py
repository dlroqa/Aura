"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, conversation_api, security_api
from .access import ACCESS_CONTEXT_HEADER, AccessClass, api_route, check_routes
from .auth import BearerAuthMiddleware, Device, TokenStore
from .config import Settings
from .device_auth import DeviceAuthStore
from .errors import ErrorCode, error_response
from .harness.leases import LeaseManager
from .harness.turns import Limits, TurnManager
from .inference import providers
from .memory import MemoryProvider, NullMemoryProvider
from .proofs import ProofVerifier, normalize_origins
from .storage import AsyncDatabase
from .storage.tiers import HotStore
from .tools.registry import PRODUCTION_TOOLS, ToolRegistry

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
    #: ``ios`` or ``browser`` (ADR-0014 §7); a browser token never reaches sensitive routes.
    client: str = "ios"
    #: Whether proof keys are enrolled; without them only ``general`` routes work (ADR-0014 §2).
    enrolled: bool = False
    #: Fingerprint of the enrolled K_unlock key (shown in the app's Settings and by ``tokens list``).
    unlock_key_id: str | None = None


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["aura-server"] = "aura-server"
    version: str
    api_version: int
    features: Features


def create_app(
    settings: Settings | None = None,
    *,
    proof_verifier: ProofVerifier | None = None,
    tools: ToolRegistry = PRODUCTION_TOOLS,
    memory: MemoryProvider | None = None,
    heartbeat_seconds: float = conversation_api.HEARTBEAT_SECONDS,
    limits: Limits | None = None,
) -> FastAPI:
    """Keyword arguments exist for tests (dependency injection, ADR-0014 §8, ADR-0016 §8). Production
    passes none of them: the verifier is built from ``AURA_PUBLIC_ORIGINS`` (there is no switch that
    accepts unproven requests), the tool registry is empty and memory is the null provider."""
    settings = settings or Settings.from_env()
    verifier = proof_verifier
    if verifier is None and settings.public_origins:
        verifier = ProofVerifier(normalize_origins(settings.public_origins))
    tokens = TokenStore(settings.tokens_file)
    device_auth = DeviceAuthStore(settings.device_auth_file)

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

    turns: TurnManager | None = None
    leases: LeaseManager | None = None
    if database is not None:
        turns = TurnManager(
            database,
            memory=memory or NullMemoryProvider(),
            tools=tools,
            hot=HotStore(),
            limits=limits or Limits(),
            device_valid=tokens.exists,
        )
        leases = LeaseManager(turns, tokens.exists)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if turns is not None:
                await turns.cancel_all_and_wait()  # persists `cancelled` for anything still streaming
            if leases is not None:
                await leases.close()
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
    app.state.tokens = tokens
    app.state.device_auth = device_auth
    app.state.proof_verifier = verifier
    app.state.turns = turns
    app.state.leases = leases
    default_profile = provider_registry.default
    features = Features(
        # Text conversation needs storage, an available provider and verifiable proofs (ADR-0014).
        text_conversation=database is not None
        and default_profile is not None
        and default_profile.available
        and verifier is not None,
    )

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(ErrorCode.INVALID_REQUEST)  # never echo the rejected input

    # Starlette: the last-added middleware is the outermost. Auth is added first so CORS wraps it and
    # 401 responses still carry CORS headers for allowed origins (the client can read the status).
    app.add_middleware(
        BearerAuthMiddleware,
        store=tokens,
        routes=lambda: app.router.routes,
        device_auth=device_auth,
        verifier=verifier,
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
        return Health(version=__version__, api_version=API_VERSION, features=features)

    @api_route(app, "/api/session", AccessClass.GENERAL, response_model=SessionInfo)
    def session(request: Request) -> SessionInfo:
        device: Device = request.scope["state"]["device"]
        keys = device_auth.keys(device.id)
        return SessionInfo(
            device_id=device.id,
            device_name=device.name,
            client=device_auth.client_class(device.id).value,
            enrolled=keys is not None,
            unlock_key_id=keys.unlock_key_id if keys else None,
        )

    security_api.register(app, device_auth, verifier)
    conversation_api.install_unavailable_handler(app)
    conversation_api.register(
        app,
        database=database,
        providers=provider_registry,
        turns=turns,
        leases=leases,
        device_valid=tokens.exists,
        heartbeat=lambda: heartbeat_seconds,
    )

    check_routes(app.router.routes)  # fail at start-up if any /api route is unclassified

    if settings.web_dist is not None and (settings.web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=settings.web_dist, html=True), name="web")

    return app
