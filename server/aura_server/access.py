"""Route access classes and the lock-screen access context (ADR-0010, gate items G-7 and G-8).

Every ``/api`` route declares one access class when it is registered (``api_route``):

- ``PUBLIC``    — explicit allow-list, no credential (``/api/health`` only).
- ``GENERAL``   — authenticated device, allowed in any access context.
- ``SENSITIVE`` — authenticated device **and** access context ``unlocked`` (history, memory, …).
- ``ADMIN``     — authenticated device **and** access context ``unlocked`` (device/security management).

``check_routes`` makes application start-up fail if an ``/api`` route has no class, so a new route
cannot silently escape authentication or the lock-screen policy.

The access context arrives in the ``Aura-Access-Context`` header, set by the paired native client
from the device's lock state. It is asserted by the client, not proven (KNOWN LIMITATION, ADR-0010
§3): it protects data from a person holding a locked phone, not from a stolen token. Anything other
than exactly ``unlocked`` (missing, ``locked``, ``unknown``, garbage) is treated as locked.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from enum import StrEnum
from typing import Any

from fastapi import FastAPI
from starlette.routing import BaseRoute, Match
from starlette.types import Scope

ACCESS_CONTEXT_HEADER = "Aura-Access-Context"
_ACCESS_CONTEXT_HEADER_BYTES = ACCESS_CONTEXT_HEADER.lower().encode("latin-1")


class AccessClass(StrEnum):
    PUBLIC = "public"
    GENERAL = "general"
    SENSITIVE = "sensitive"
    ADMIN = "admin"


#: Classes that additionally require the device to be unlocked.
REQUIRES_UNLOCKED = frozenset({AccessClass.SENSITIVE, AccessClass.ADMIN})

_ATTR = "aura_access"


def api_route(
    app: FastAPI, path: str, access: AccessClass, **kwargs: Any
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """``@app.get`` with a mandatory access class. Only GET is used so far."""
    if not path.startswith("/api/"):
        raise ValueError(f"API routes live under /api/: {path}")

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        app.get(path, openapi_extra={_ATTR: access.value}, **kwargs)(fn)
        return fn

    return decorator


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def route_access(route: BaseRoute) -> AccessClass | None:
    extra = getattr(route, "openapi_extra", None) or {}
    value = extra.get(_ATTR)
    return AccessClass(value) if value is not None else None


def check_routes(routes: Iterable[BaseRoute]) -> dict[str, AccessClass]:
    """Returns ``{path: class}`` for every ``/api`` route; raises if any route is unclassified."""
    table: dict[str, AccessClass] = {}
    missing: list[str] = []
    for route in routes:
        path = getattr(route, "path", "")
        if not _is_api(path):
            continue
        access = route_access(route)
        if access is None:
            missing.append(path)
        else:
            table[path] = access
    if missing:
        raise RuntimeError(f"API routes without an access class (use api_route): {sorted(missing)}")
    return table


def resolve(routes: Iterable[BaseRoute], scope: Scope) -> AccessClass | None:
    """Access class of the route whose path matches this request (any method), or None."""
    for route in routes:
        match, _ = route.matches(scope)
        if match != Match.NONE:
            return route_access(route)
    return None


def context_is_unlocked(scope: Scope) -> bool:
    for key, value in scope.get("headers", []):
        if key == _ACCESS_CONTEXT_HEADER_BYTES:
            return bool(value == b"unlocked")
    return False
