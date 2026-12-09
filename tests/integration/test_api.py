from pathlib import Path

from fastapi.testclient import TestClient

from aura_server import __version__
from aura_server.app import create_app
from aura_server.config import Settings


def client(**kwargs: object) -> TestClient:
    return TestClient(create_app(Settings(**kwargs)))  # type: ignore[arg-type]


def test_health_reports_version_and_no_unimplemented_features() -> None:
    r = client().get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "status": "ok",
        "service": "aura-server",
        "version": __version__,
        "api_version": 1,
        "features": {"text_conversation": False, "voice": False, "duplex": False, "memory": False},
    }


def test_cors_allows_capacitor_android_origin() -> None:
    r = client().get("/api/health", headers={"Origin": "https://localhost"})
    assert r.headers["access-control-allow-origin"] == "https://localhost"


def test_cors_rejects_unknown_origin() -> None:
    r = client().get("/api/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers


def test_cors_preflight_rejects_unknown_origin() -> None:
    r = client().options(
        "/api/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}
    )
    assert r.status_code == 400


def test_api_docs_disabled() -> None:
    c = client()
    assert c.get("/docs").status_code == 404
    assert c.get("/openapi.json").status_code == 404


def test_serves_web_dist_when_configured(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><title>Aura</title>")
    c = client(web_dist=tmp_path)
    r = c.get("/")
    assert r.status_code == 200
    assert "<title>Aura</title>" in r.text
    assert c.get("/api/health").status_code == 200  # API is not shadowed by the static mount


def test_no_static_mount_without_index(tmp_path: Path) -> None:
    assert client(web_dist=tmp_path).get("/").status_code == 404
