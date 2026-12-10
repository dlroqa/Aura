"""Run the server: ``python -m aura_server`` (configure with AURA_* environment variables)."""

from __future__ import annotations

import uvicorn

from .app import create_app
from .auth import install_log_redaction
from .config import Settings


def main() -> None:
    settings = Settings.from_env()
    install_log_redaction()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
