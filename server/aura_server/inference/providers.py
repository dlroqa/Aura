"""Provider profiles: server configuration only (ADR-0011 §2, owner decision D-2).

A TOML file named by ``AURA_PROVIDERS_FILE`` (stdlib ``tomllib``), edited by the owner on the host::

    default = "synthetic"
    allow_plain_http_hosts = []           # loopback or tailnet inference hosts only

    [[profiles]]
    id = "synthetic"
    display_name = "Synthetic (fake provider)"
    kind = "fake"                         # fake | openai_compatible
    fake_script = "default"               # fake only: default | slow | lease_probe | stall | fail_<failure>
    # base_url = "https://…"  model = "…"  key_file = "/run/secrets/provider_key"
    # timeouts = { connect = 10, first_event = 60, idle = 60, total = 300 }
    # include_usage = false  token_limit_field = "max_completion_tokens"  max_output_tokens = 1024

Rules enforced at load (start-up fails on any violation):

- The API key is read only from ``key_file``: a regular file, **not readable by group or others**
  (mode ``& 0o077 == 0``), at most 4 KiB, not empty. Never an environment variable or argument, never
  logged, never returned. Every loaded key is registered with the log redaction filter.
- ``base_url`` must be ``https://`` unless its host is listed in ``allow_plain_http_hosts``; no
  credentials, query or fragment in the URL; literal IP addresses in link-local and cloud-metadata
  ranges are refused. Host names are resolved and checked per request by the network adapter (M1B):
  KNOWN LIMITATION, ADR-0011 §2 (rebinding window; only the owner writes profiles).
- ``openai_compatible`` profiles are validated, but **no network adapter exists in M1A**: such a profile
  is reported ``available: false`` and selecting it fails with ``provider_misconfigured``.
- No route creates or edits profiles (an ``admin`` route would need a new ADR).
"""

from __future__ import annotations

import ipaddress
import logging
import stat
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..errors import ErrorCode
from .base import InferenceAdapter
from .fake import NAMED_SCRIPTS, FakeAdapter, named_script
from .guard import Timeouts

MAX_KEY_BYTES = 4096
KINDS = ("fake", "openai_compatible")
_REFUSED_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in (
        "169.254.0.0/16",  # IPv4 link-local, incl. 169.254.169.254 cloud metadata
        "fe80::/10",  # IPv6 link-local
        "fd00:ec2::254/128",  # AWS IPv6 metadata
        "100.100.100.200/32",  # Alibaba Cloud metadata
    )
)


class ProviderConfigError(ValueError):
    """The providers file violates a rule; start-up must stop. Messages never contain key material."""


class Secret:
    """A key that never prints itself."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "Secret(**redacted**)"

    __str__ = __repr__


class SecretRedactionFilter(logging.Filter):
    """Replaces any registered secret in formatted log messages (canary checks, M1 A-4)."""

    def __init__(self) -> None:
        super().__init__("aura-secret-redaction")
        self._secrets: set[str] = set()

    def register(self, secret: Secret) -> None:
        if secret.reveal():
            self._secrets.add(secret.reveal())

    def filter(self, record: logging.LogRecord) -> bool:
        if not self._secrets:
            return True
        message = record.getMessage()
        redacted = message
        for value in self._secrets:
            redacted = redacted.replace(value, "[redacted]")
        if redacted != message:
            record.msg, record.args = redacted, None
        if record.exc_text:
            for value in self._secrets:
                record.exc_text = record.exc_text.replace(value, "[redacted]")
        return True


REDACTION = SecretRedactionFilter()


def install_secret_redaction(
    loggers: Iterable[str] = ("", "uvicorn", "uvicorn.error", "uvicorn.access"),
) -> None:
    for name in loggers:
        logger = logging.getLogger(name)
        if REDACTION not in logger.filters:
            logger.addFilter(REDACTION)
        for handler in logger.handlers:
            if REDACTION not in handler.filters:
                handler.addFilter(REDACTION)


@dataclass(frozen=True)
class ProviderProfile:
    id: str
    display_name: str
    kind: str
    base_url: str | None = None
    model: str | None = None
    key: Secret | None = field(default=None, repr=False)
    timeouts: Timeouts = Timeouts()
    include_usage: bool = False
    token_limit_field: str = "max_completion_tokens"  # noqa: S105 (a field name, not a secret)
    max_output_tokens: int | None = None
    fake_script: str = "default"

    @property
    def configured(self) -> bool:
        return self.kind == "fake" or self.key is not None

    @property
    def available(self) -> bool:
        """Whether this build has an adapter for the profile (M1A: fake only)."""
        return self.kind == "fake"

    def public(self, default_id: str | None) -> dict[str, Any]:
        """What ``GET /api/providers`` shows: never the key, URL or key file."""
        return {
            "id": self.id,
            "display_name": self.display_name,
            "kind": self.kind,
            "model": self.model,
            "configured": self.configured,
            "available": self.available,
            "default": self.id == default_id,
        }


@dataclass(frozen=True)
class ProviderRegistry:
    profiles: tuple[ProviderProfile, ...] = ()
    default_id: str | None = None

    def get(self, profile_id: str | None) -> ProviderProfile | None:
        wanted = profile_id or self.default_id
        return next((p for p in self.profiles if p.id == wanted), None)

    @property
    def default(self) -> ProviderProfile | None:
        return self.get(None)


class ProviderUnavailableError(Exception):
    def __init__(self, code: ErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


def build_adapter(profile: ProviderProfile) -> InferenceAdapter:
    if profile.kind == "fake":
        return FakeAdapter(scripts=(named_script(profile.fake_script),))
    raise ProviderUnavailableError(ErrorCode.PROVIDER_MISCONFIGURED)


def read_key_file(path: Path) -> Secret:
    try:
        info = path.stat()
    except FileNotFoundError:
        raise ProviderConfigError(f"key file {path} does not exist") from None
    if not stat.S_ISREG(info.st_mode):
        raise ProviderConfigError(f"key file {path} is not a regular file")
    if info.st_mode & 0o077:
        raise ProviderConfigError(
            f"key file {path} is readable or writable by group or others "
            f"(mode {stat.S_IMODE(info.st_mode):o}); use chmod 600"
        )
    if info.st_size > MAX_KEY_BYTES:
        raise ProviderConfigError(f"key file {path} is larger than {MAX_KEY_BYTES} bytes")
    try:
        with path.open("rb") as f:
            value = f.read(MAX_KEY_BYTES + 1).decode("utf-8").strip()
    except OSError, UnicodeDecodeError:
        raise ProviderConfigError(f"key file {path} cannot be read as UTF-8 text") from None
    if not value:
        raise ProviderConfigError(f"key file {path} is empty")
    secret = Secret(value)
    REDACTION.register(secret)
    return secret


def check_base_url(url: str, allow_plain_http_hosts: Iterable[str]) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http"):
        raise ProviderConfigError(f"base_url must be https:// (got scheme {parts.scheme!r})")
    host = (parts.hostname or "").lower()
    if not host:
        raise ProviderConfigError("base_url has no host")
    if parts.username or parts.password:
        raise ProviderConfigError("base_url must not contain credentials")
    if parts.query or parts.fragment:
        raise ProviderConfigError("base_url must not contain a query or fragment")
    if parts.scheme == "http" and host not in {h.lower() for h in allow_plain_http_hosts}:
        raise ProviderConfigError(f"base_url must be https:// unless {host!r} is in allow_plain_http_hosts")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return  # a host name: resolved and checked per request by the network adapter (M1B)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if any(address in network for network in _REFUSED_NETWORKS):
        raise ProviderConfigError(f"base_url host {host} is in a refused link-local or metadata range")


def _timeouts(raw: Mapping[str, Any] | None) -> Timeouts:
    if raw is None:
        return Timeouts()
    unknown = set(raw) - {"connect", "first_event", "idle", "total"}
    if unknown:
        raise ProviderConfigError(f"unknown timeout fields {sorted(unknown)}")
    values = {k: float(v) for k, v in raw.items()}
    if any(v <= 0 for v in values.values()):
        raise ProviderConfigError("timeouts must be positive")
    return Timeouts(**values)


_PROFILE_FIELDS = {
    "id",
    "display_name",
    "kind",
    "base_url",
    "model",
    "key_file",
    "timeouts",
    "include_usage",
    "token_limit_field",
    "max_output_tokens",
    "fake_script",
}


def parse(data: Mapping[str, Any], base_dir: Path) -> ProviderRegistry:
    unknown_top = set(data) - {"default", "allow_plain_http_hosts", "profiles"}
    if unknown_top:
        raise ProviderConfigError(f"unknown top-level fields {sorted(unknown_top)}")
    allow = tuple(str(h) for h in data.get("allow_plain_http_hosts", []))
    profiles: list[ProviderProfile] = []
    for raw in data.get("profiles", []):
        unknown = set(raw) - _PROFILE_FIELDS
        if unknown:
            raise ProviderConfigError(f"unknown profile fields {sorted(unknown)}")
        pid = str(raw.get("id", "")).strip()
        if not pid or any(p.id == pid for p in profiles):
            raise ProviderConfigError(f"profile id missing or duplicated: {pid!r}")
        kind = raw.get("kind")
        if kind not in KINDS:
            raise ProviderConfigError(f"profile {pid}: kind must be one of {KINDS}")
        base_url = raw.get("base_url")
        if base_url is not None:
            check_base_url(str(base_url), allow)
        if kind == "openai_compatible" and (base_url is None or not raw.get("model")):
            raise ProviderConfigError(f"profile {pid}: openai_compatible needs base_url and model")
        key: Secret | None = None
        if raw.get("key_file") is not None:
            key_path = Path(str(raw["key_file"]))
            key = read_key_file(key_path if key_path.is_absolute() else base_dir / key_path)
        script = str(raw.get("fake_script", "default"))
        if kind == "fake" and script not in NAMED_SCRIPTS:
            raise ProviderConfigError(f"profile {pid}: unknown fake_script {script!r}")
        token_field = str(raw.get("token_limit_field", "max_completion_tokens"))
        if token_field not in ("max_completion_tokens", "max_tokens"):
            raise ProviderConfigError(
                f"profile {pid}: token_limit_field must be max_completion_tokens or max_tokens"
            )
        max_out = raw.get("max_output_tokens")
        profiles.append(
            ProviderProfile(
                id=pid,
                display_name=str(raw.get("display_name", pid)),
                kind=kind,
                base_url=str(base_url) if base_url is not None else None,
                model=str(raw["model"]) if raw.get("model") is not None else None,
                key=key,
                timeouts=_timeouts(raw.get("timeouts")),
                include_usage=bool(raw.get("include_usage", False)),
                token_limit_field=token_field,
                max_output_tokens=int(max_out) if max_out is not None else None,
                fake_script=script,
            )
        )
    default_id = data.get("default")
    if default_id is None and profiles:
        default_id = profiles[0].id
    if default_id is not None and not any(p.id == default_id for p in profiles):
        raise ProviderConfigError(f"default profile {default_id!r} is not defined")
    return ProviderRegistry(tuple(profiles), default_id)


def load(path: Path | None) -> ProviderRegistry:
    """No file configured → no profiles (conversation stays unavailable)."""
    if path is None:
        return ProviderRegistry()
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise ProviderConfigError(f"providers file {path} does not exist") from None
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        # tomllib messages quote positions, not values; still, never echo file content.
        raise ProviderConfigError(f"providers file {path} is not valid TOML") from exc
    return parse(data, path.parent)
