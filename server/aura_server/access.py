"""Route access classes and the lock-screen access context (ADR-0010, gate items G-7 and G-8).

Every ``/api`` route declares one access class when it is registered (``api_route``):

- ``PUBLIC``    — explicit allow-list, no credential (``/api/health`` only).
- ``GENERAL``   — authenticated device, allowed in any access context.
- ``SENSITIVE`` — authenticated device **and** access context ``unlocked`` (history, memory, …) **and**,
  from M1A, an enrolled ``ios`` device with a valid request proof (ADR-0014 §3, ``proofs.py``).
- ``ADMIN``     — as ``SENSITIVE``, and the proof must be a K_presence proof over a single-use challenge
  for the route's privileged operation (``presence_op``; ADR-0014 §5).

``check_routes`` makes application start-up fail if an ``/api`` route has no class, so a new route
cannot silently escape authentication or the lock-screen policy.

The access context arrives in the ``Aura-Access-Context`` header, set by the paired native client
from the device's lock state. It is asserted by the client, not proven (KNOWN LIMITATION, ADR-0010
§3): it protects data from a person holding a locked phone, not from a stolen token. Anything other
than exactly ``unlocked`` (missing, ``locked``, ``unknown``, garbage) is treated as locked.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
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
#: Classes that require an enrolled device and a request proof (ADR-0014).
REQUIRES_PROOF = REQUIRES_UNLOCKED
_STRICTNESS = {AccessClass.PUBLIC: 0, AccessClass.GENERAL: 1, AccessClass.SENSITIVE: 2, AccessClass.ADMIN: 3}

_ATTR = "aura_access"
_OP_ATTR = "aura_presence_op"


@dataclass(frozen=True)
class RouteMeta:
    access: AccessClass
    presence_op: str | None = None


def api_route(
    app: FastAPI,
    path: str,
    access: AccessClass,
    *,
    methods: tuple[str, ...] = ("GET",),
    presence_op: str | None = None,
    **kwargs: Any,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """``@app.api_route`` with a mandatory access class (and, for ``ADMIN``, the privileged operation
    whose challenge the K_presence proof must carry)."""
    if not path.startswith("/api/"):
        raise ValueError(f"API routes live under /api/: {path}")
    if (access is AccessClass.ADMIN) != (presence_op is not None):
        raise ValueError("ADMIN routes, and only they, name a presence_op")
    extra: dict[str, Any] = {_ATTR: access.value}
    if presence_op is not None:
        extra[_OP_ATTR] = presence_op

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        app.api_route(path, methods=list(methods), openapi_extra=extra, **kwargs)(fn)
        return fn

    return decorator


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def route_access(route: BaseRoute) -> AccessClass | None:
    extra = getattr(route, "openapi_extra", None) or {}
    value = extra.get(_ATTR)
    return AccessClass(value) if value is not None else None


def route_meta(route: BaseRoute) -> RouteMeta | None:
    access = route_access(route)
    if access is None:
        return None
    extra = getattr(route, "openapi_extra", None) or {}
    return RouteMeta(access, extra.get(_OP_ATTR))


def route_table(routes: Iterable[BaseRoute]) -> dict[str, AccessClass]:
    """``{"METHOD path": class}`` for every classified ``/api`` route."""
    table: dict[str, AccessClass] = {}
    for route in routes:
        path = getattr(route, "path", "")
        access = route_access(route)
        if _is_api(path) and access is not None:
            for method in sorted(getattr(route, "methods", None) or {"GET"}):
                table[f"{method} {path}"] = access
    return table


def check_routes(routes: Iterable[BaseRoute]) -> dict[str, AccessClass]:
    """Returns ``{path: class}`` for every ``/api`` route (the strictest class when one path has
    several methods); raises if any route is unclassified."""
    table: dict[str, AccessClass] = {}
    missing: list[str] = []
    for route in routes:
        path = getattr(route, "path", "")
        if not _is_api(path):
            continue
        access = route_access(route)
        if access is None:
            missing.append(path)
        elif path not in table or _STRICTNESS[access] > _STRICTNESS[table[path]]:
            table[path] = access
    if missing:
        raise RuntimeError(f"API routes without an access class (use api_route): {sorted(missing)}")
    return table


def resolve_meta(routes: Iterable[BaseRoute], scope: Scope) -> RouteMeta | None:
    """Metadata of the route that fully matches this request. If only the path matches (another
    method), the **strictest** class among those routes, so a wrong method never weakens the check."""
    partial: RouteMeta | None = None
    for route in routes:
        match, _ = route.matches(scope)
        if match == Match.FULL:
            return route_meta(route)
        if match == Match.PARTIAL:
            meta = route_meta(route)
            if meta is not None and (
                partial is None or _STRICTNESS[meta.access] > _STRICTNESS[partial.access]
            ):
                partial = RouteMeta(meta.access)
    return partial


def resolve(routes: Iterable[BaseRoute], scope: Scope) -> AccessClass | None:
    """Access class for this request (see ``resolve_meta``), or None."""
    meta = resolve_meta(routes, scope)
    return meta.access if meta else None


def context_is_unlocked(scope: Scope) -> bool:
    for key, value in scope.get("headers", []):
        if key == _ACCESS_CONTEXT_HEADER_BYTES:
            return bool(value == b"unlocked")
    return False
