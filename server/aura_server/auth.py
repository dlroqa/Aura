"""Per-device bearer-token authentication (ADR-0007).

- Tokens are 256-bit random values issued once by ``python -m aura_server.tokens issue``; the server
  stores only their SHA-256 digests (high-entropy tokens need no slow hash or salt), with an id and a
  device name, in ``AURA_TOKENS_FILE`` (JSON). Revoking removes the entry; the file is re-read when it
  changes, so revocation takes effect on the next request without a restart.
- Every ``/api/*`` route requires ``Authorization: Bearer <token>`` unless its declared access class
  is ``PUBLIC`` (ADR-0010; today only ``/api/health``). Unknown ``/api/*`` paths also answer 401
  without a token (no route enumeration). ``SENSITIVE``/``ADMIN`` routes additionally answer 403
  unless the client reports an unlocked device (``access.py``) **and** (M1A, ADR-0014) the token is an
  ``ios`` token with enrolled proof keys and the request carries a valid proof (``proofs.py``).
  ``admin`` routes need a K_presence proof over a single-use challenge for their operation.
- Every ``/api`` response carries the current proof epoch (``Aura-Proof-Epoch``) so the native
  client can sign fresh proofs.
- Fails closed: with no tokens file or no tokens, every protected route answers 401.
- Never logs or echoes a presented token. Tokens in query strings are rejected.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.routing import BaseRoute
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from starlette.websockets import WebSocketClose

from .access import REQUIRES_PROOF, REQUIRES_UNLOCKED, AccessClass, context_is_unlocked, resolve_meta
from .device_auth import ClientClass, DeviceAuthStore, file_lock
from .errors import ErrorCode, error_body
from .proofs import EPOCH_HEADER, ProofError, ProofVerifier, request_target

log = logging.getLogger("aura_server.auth")

TOKEN_BYTES = 32
MAX_PROOFED_BODY = 64 * 1024


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    sha256: str
    created: str


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class TokenStore:
    """Hashed tokens in a JSON file: ``{"devices": [{"id", "name", "sha256", "created"}]}``."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._mtime: float | None = None
        self._devices: tuple[Device, ...] = ()

    def devices(self) -> tuple[Device, ...]:
        if self.path is None:
            return ()
        try:
            mtime = self.path.stat().st_mtime_ns
        except FileNotFoundError:
            self._mtime, self._devices = None, ()
            return ()
        if mtime != self._mtime:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._devices = tuple(Device(**d) for d in data.get("devices", []))
            self._mtime = mtime
        return self._devices

    def verify(self, token: str) -> Device | None:
        presented = digest(token)
        match: Device | None = None
        # Compare against every entry in constant time per entry; do not stop at the first match.
        for device in self.devices():
            if hmac.compare_digest(presented, device.sha256):
                match = device
        return match

    # --- administration (CLI) ---

    def exists(self, device_id: str) -> bool:
        """Whether the device's token is still valid (revocation check during streams)."""
        return any(d.id == device_id for d in self.devices())

    def _write(self, devices: list[Device]) -> None:
        if self.path is None:
            raise RuntimeError("AURA_TOKENS_FILE is not set")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        payload = {"devices": [d.__dict__ for d in devices]}
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp, self.path)

    def issue(self, name: str) -> tuple[Device, str]:
        """Creates a device token. The plaintext token is returned once and never stored."""
        token = secrets.token_urlsafe(TOKEN_BYTES)
        device = Device(
            id=secrets.token_hex(4),
            name=name,
            sha256=digest(token),
            created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )
        assert self.path is not None  # noqa: S101 (checked by _write)
        with file_lock(self.path.parent):
            self._mtime = None
            self._write([*self.devices(), device])
        return device, token

    def revoke(self, device_id: str, device_auth: DeviceAuthStore | None = None) -> bool:
        """Removes the token (effective on the next request) and then its enrolled keys."""
        if self.path is None:
            return False
        with file_lock(self.path.parent):
            self._mtime = None
            devices = list(self.devices())
            kept = [d for d in devices if d.id != device_id]
            if len(kept) == len(devices):
                return False
            self._write(kept)
        if device_auth is not None:
            device_auth.remove(device_id)
        return True


class RedactQueryFilter(logging.Filter):
    """Strips query strings from uvicorn access-log lines so a credential sent in a URL by a faulty
    client is never written to logs. uvicorn's access record args are
    (client_addr, method, full_path, http_version, status_code)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str) and "?" in args[2]:
            record.args = (args[0], args[1], args[2].split("?", 1)[0] + "?[redacted]", args[3], args[4])
        return True


def install_log_redaction() -> None:
    logging.getLogger("uvicorn.access").addFilter(RedactQueryFilter())


def _unauthorized(detail: str) -> JSONResponse:
    body = {"detail": detail, **error_body(ErrorCode.UNAUTHORIZED)}
    return JSONResponse(body, status_code=401, headers={"WWW-Authenticate": "Bearer"})


def _forbidden(detail: str, code: ErrorCode = ErrorCode.LOCKED, **extra: object) -> JSONResponse:
    body = {"detail": detail, **error_body(code)}
    body["error"].update(extra)
    status = 429 if code is ErrorCode.RATE_LIMITED else 403
    headers = {"Retry-After": "60"} if code is ErrorCode.RATE_LIMITED else None
    return JSONResponse(body, status_code=status, headers=headers)


class BearerAuthMiddleware:
    """ASGI middleware guarding ``/api/*``. Sets ``scope["state"]["device"]`` on success, and for
    ``sensitive``/``admin`` routes also ``scope["state"]["proof"]`` (a ``VerifiedProof``).

    ``routes`` returns the application's routes (read lazily, after they are registered)."""

    def __init__(
        self,
        app: ASGIApp,
        store: TokenStore,
        routes: Callable[[], Iterable[BaseRoute]],
        device_auth: DeviceAuthStore | None = None,
        verifier: ProofVerifier | None = None,
    ) -> None:
        self.app = app
        self.store = store
        self.routes = routes
        self.device_auth = device_auth or DeviceAuthStore(None)
        self.verifier = verifier

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path: str = scope.get("path", "")
        if not (path == "/api" or path.startswith("/api/")):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            # Fail closed: no WebSocket API exists yet, and its handshake authentication has to be
            # designed and tested before one is added (docs/SECURITY.md, Future transports).
            log.warning("rejected WebSocket connection to %s (not supported)", path)
            return await WebSocketClose(code=1008)(scope, receive, send)
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        send = self._with_epoch(send)
        meta = resolve_meta(self.routes(), scope)
        access = meta.access if meta else None
        if access is AccessClass.PUBLIC:
            return await self.app(scope, receive, send)
        if scope.get("method") == "OPTIONS":  # CORS preflight carries no credentials by design
            return await self.app(scope, receive, send)
        query = scope.get("query_string", b"").lower()
        if b"token=" in query or b"access_token=" in query:
            log.warning("rejected credential in query string for %s", path)
            return await _unauthorized("Credentials are not accepted in the URL")(scope, receive, send)
        header = b""
        for key, value in scope.get("headers", []):
            if key == b"authorization":
                header = value
                break
        scheme, _, token = header.decode("latin-1").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return await _unauthorized("Missing bearer token")(scope, receive, send)
        device = self.store.verify(token.strip())
        if device is None:
            log.warning("rejected invalid bearer token for %s", path)  # never log the token
            return await _unauthorized("Invalid token")(scope, receive, send)
        if access in REQUIRES_UNLOCKED and not context_is_unlocked(scope):
            log.info("denied %s route %s: device not reported unlocked", access, path)
            return await _forbidden("This requires an unlocked device")(scope, receive, send)
        scope.setdefault("state", {})["device"] = device
        if access in REQUIRES_PROOF:
            assert meta is not None  # noqa: S101 (access is not None here)
            return await self._proofed(scope, receive, send, device, meta.presence_op)
        return await self.app(scope, receive, send)

    async def _proofed(
        self, scope: Scope, receive: Receive, send: Send, device: Device, presence_op: str | None
    ) -> None:
        path = scope.get("path", "")
        if self.device_auth.client_class(device.id) is ClientClass.BROWSER:
            log.info("denied %s for device %s: browser token", path, device.id)
            return await _forbidden("Not available on this client", ErrorCode.FORBIDDEN_CLIENT)(
                scope, receive, send
            )
        body = await _read_body(receive, MAX_PROOFED_BODY)
        if body is None:
            response = JSONResponse(error_body(ErrorCode.INVALID_REQUEST), status_code=413)
            return await response(scope, receive, send)
        proof_header = None
        for key, value in scope.get("headers", []):
            if key == b"aura-proof":
                proof_header = value.decode("latin-1")
                break
        if self.verifier is None:
            log.warning("denied %s: no public origin configured, proofs cannot verify", path)
            return await _forbidden("Proofs are not configured", ErrorCode.PROOF_INVALID)(
                scope, receive, send
            )
        try:
            proof = self.verifier.verify(
                header=proof_header,
                keys=self.device_auth.keys(device.id),
                device_id=device.id,
                method=scope["method"],
                target=request_target(scope.get("raw_path") or path.encode(), scope.get("query_string", b"")),
                body=body,
                require_presence_for=presence_op,
            )
        except ProofError as err:
            # Audit line: device id, route, reason. Never the proof, token or body.
            log.warning("denied %s %s for device %s: %s", scope["method"], path, device.id, err.reason)
            extra: dict[str, object] = {}
            if err.code is ErrorCode.PROOF_STALE:
                extra = {"server_time": int(self.verifier.wall_clock())}
            return await _forbidden(err.reason, err.code, **extra)(scope, receive, send)
        log.info("allowed %s %s for device %s (%s key)", scope["method"], path, device.id, proof.key_kind)
        scope["state"]["proof"] = proof
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        return await self.app(scope, replay, send)

    def _with_epoch(self, send: Send) -> Send:
        verifier = self.verifier
        if verifier is None:
            return send

        async def wrapped(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers[EPOCH_HEADER] = verifier.current_epoch()
            await send(message)

        return wrapped


async def _read_body(receive: Receive, limit: int) -> bytes | None:
    chunks: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return b"".join(chunks)
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
        if not message.get("more_body", False):
            return b"".join(chunks)
