"""Run the server: ``python -m aura_server`` (configure with AURA_* environment variables)."""

from __future__ import annotations

import logging

import uvicorn

from .app import create_app
from .auth import install_log_redaction
from .config import Settings
from .inference.providers import REDACTION, install_secret_redaction


def configure_aura_logging() -> None:
    """INFO audit lines from ``aura_server.*`` (ids, routes, outcomes; never content, tokens or proofs).
    The key-redaction filter sits on the handler, so it also covers records from child loggers."""
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s %(message)s"))
    handler.addFilter(REDACTION)
    logger = logging.getLogger("aura_server")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    logger.propagate = False


def main() -> None:
    settings = Settings.from_env()
    app = create_app(settings)
    config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="info")  # sets up logging
    install_log_redaction()
    install_secret_redaction()  # uvicorn's handlers exist now
    configure_aura_logging()
    uvicorn.Server(config).run()


if __name__ == "__main__":
    main()
