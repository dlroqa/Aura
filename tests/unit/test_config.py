from pathlib import Path

from aura_server.config import DEFAULT_ALLOWED_ORIGINS, Settings


def test_defaults_when_env_empty() -> None:
    s = Settings.from_env({})
    assert s.allowed_origins == DEFAULT_ALLOWED_ORIGINS
    assert s.web_dist is None
    assert s.host == "127.0.0.1"
    assert s.port == 8000


def test_env_overrides() -> None:
    s = Settings.from_env(
        {
            "AURA_ALLOWED_ORIGINS": " https://a.example , https://b.example,",
            "AURA_WEB_DIST": "/srv/web",
            "AURA_HOST": "0.0.0.0",  # noqa: S104
            "AURA_PORT": "9000",
        }
    )
    assert s.allowed_origins == ("https://a.example", "https://b.example")
    assert s.web_dist == Path("/srv/web")
    assert s.host == "0.0.0.0"  # noqa: S104
    assert s.port == 9000
