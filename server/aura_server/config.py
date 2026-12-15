"""Server configuration, read from environment variables only (no secrets in source)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Origins the bundled clients run on. Verified in @capacitor/cli 9.1.1 source:
# Android serves the app from https://localhost (androidScheme default "https"),
# iOS from capacitor://localhost. 5173/4173 are the Vite dev and preview servers.
DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = (
    "https://localhost",
    "capacitor://localhost",
    "http://localhost:5173",
    "http://localhost:4173",
)


def _split(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    allowed_origins: tuple[str, ...] = DEFAULT_ALLOWED_ORIGINS
    web_dist: Path | None = None  # built web client to serve at "/", if present
    host: str = "127.0.0.1"
    port: int = 8000
    tokens_file: Path | None = None  # hashed device tokens (ADR-0007); None = no device can authenticate
    database_file: Path | None = None  # authoritative SQLite store (ADR-0013); None = no history storage
    providers_file: Path | None = None  # provider profiles TOML (ADR-0011 §2); None = no provider
    # https origins clients use to reach this server (signed into every proof, ADR-0014 §3). Empty =
    # no proof can verify, so sensitive routes stay closed (fail closed).
    public_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        env = dict(os.environ) if env is None else env
        origins = _split(env.get("AURA_ALLOWED_ORIGINS", "")) or DEFAULT_ALLOWED_ORIGINS
        dist = env.get("AURA_WEB_DIST", "").strip()
        tokens = env.get("AURA_TOKENS_FILE", "").strip()
        database = env.get("AURA_DATABASE_FILE", "").strip()
        providers = env.get("AURA_PROVIDERS_FILE", "").strip()
        public = _split(env.get("AURA_PUBLIC_ORIGINS", ""))
        return cls(
            allowed_origins=origins,
            web_dist=Path(dist) if dist else None,
            host=env.get("AURA_HOST", "127.0.0.1"),
            port=int(env.get("AURA_PORT", "8000")),
            tokens_file=Path(tokens) if tokens else None,
            database_file=Path(database) if database else None,
            providers_file=Path(providers) if providers else None,
            public_origins=public,
        )

    @property
    def device_auth_file(self) -> Path | None:
        """Enrolled proof keys and client classes live next to the tokens file (ADR-0014)."""
        return self.tokens_file.with_name("device-auth.json") if self.tokens_file else None
