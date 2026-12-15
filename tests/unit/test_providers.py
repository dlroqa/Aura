"""Secure provider configuration (ADR-0011 §2; M1 acceptance A-4 server part). Synthetic keys only."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aura_server.app import create_app
from aura_server.config import Settings
from aura_server.errors import ErrorCode
from aura_server.inference.fake import FakeAdapter
from aura_server.inference.providers import (
    REDACTION,
    ProviderConfigError,
    ProviderUnavailableError,
    Secret,
    build_adapter,
    check_base_url,
    load,
)

CANARY_KEY = "sk-aura-synthetic-canary-key-0123456789abcdef"


def key_file(tmp_path: Path, mode: int = 0o600, content: str = CANARY_KEY) -> Path:
    path = tmp_path / "provider.key"
    path.write_text(content + "\n", encoding="utf-8")
    os.chmod(path, mode)
    return path


def providers_file(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "providers.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_no_file_means_no_profiles() -> None:
    registry = load(None)
    assert registry.profiles == () and registry.default is None


def test_fake_profile_with_key_file_loads_and_never_shows_the_key(tmp_path: Path) -> None:
    key = key_file(tmp_path)
    path = providers_file(
        tmp_path,
        f"""
default = "synthetic"
[[profiles]]
id = "synthetic"
display_name = "Synthetic"
kind = "fake"
fake_script = "slow"
key_file = "{key}"
timeouts = {{ first_event = 5, idle = 5, total = 30 }}
""",
    )
    registry = load(path)
    profile = registry.default
    assert profile is not None and profile.id == "synthetic" and profile.fake_script == "slow"
    assert profile.key is not None and profile.key.reveal() == CANARY_KEY
    assert profile.timeouts.total == 30
    assert CANARY_KEY not in repr(profile) and CANARY_KEY not in str(profile.key)
    public = profile.public(registry.default_id)
    assert public == {
        "id": "synthetic",
        "display_name": "Synthetic",
        "kind": "fake",
        "model": None,
        "configured": True,
        "available": True,
        "default": True,
    }
    assert isinstance(build_adapter(profile), FakeAdapter)


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o620, 0o644])
def test_key_file_readable_or_writable_by_others_is_refused(tmp_path: Path, mode: int) -> None:
    key = key_file(tmp_path, mode)
    path = providers_file(tmp_path, f'[[profiles]]\nid = "p"\nkind = "fake"\nkey_file = "{key}"\n')
    with pytest.raises(ProviderConfigError, match="chmod 600") as err:
        load(path)
    assert CANARY_KEY not in str(err.value)


def test_empty_missing_or_oversized_key_file_is_refused(tmp_path: Path) -> None:
    for content in ("", "x" * 5000):
        key = key_file(tmp_path, content=content)
        path = providers_file(tmp_path, f'[[profiles]]\nid = "p"\nkind = "fake"\nkey_file = "{key}"\n')
        with pytest.raises(ProviderConfigError):
            load(path)
    path = providers_file(tmp_path, '[[profiles]]\nid = "p"\nkind = "fake"\nkey_file = "/no/such/key"\n')
    with pytest.raises(ProviderConfigError, match="does not exist"):
        load(path)


@pytest.mark.parametrize(
    "url",
    [
        "http://provider.example/v1",  # plain HTTP to a host that is not allow-listed
        "ftp://provider.example/v1",
        "https://user:pass@provider.example/v1",
        "https://provider.example/v1?key=x",
        "https://169.254.169.254/latest",
        "https://[fe80::1]/v1",
        "https://[::ffff:169.254.169.254]/v1",
        "https://100.100.100.200/v1",
        "https:///v1",
    ],
)
def test_refused_base_urls(url: str) -> None:
    with pytest.raises(ProviderConfigError):
        check_base_url(url, ())


def test_plain_http_only_for_allow_listed_hosts() -> None:
    check_base_url("http://127.0.0.1:8080/v1", ("127.0.0.1",))
    check_base_url("https://provider.example/v1", ())
    with pytest.raises(ProviderConfigError):
        check_base_url("http://127.0.0.2:8080/v1", ("127.0.0.1",))


def test_openai_compatible_is_validated_but_unavailable_in_m1a(tmp_path: Path) -> None:
    key = key_file(tmp_path)
    path = providers_file(
        tmp_path,
        f"""
[[profiles]]
id = "real"
kind = "openai_compatible"
base_url = "https://provider.example/v1"
model = "synthetic-model"
key_file = "{key}"
""",
    )
    profile = load(path).default
    assert profile is not None and profile.configured and not profile.available
    with pytest.raises(ProviderUnavailableError) as err:
        build_adapter(profile)
    assert err.value.code is ErrorCode.PROVIDER_MISCONFIGURED


@pytest.mark.parametrize(
    "body",
    [
        'surprise = 1\n[[profiles]]\nid = "p"\nkind = "fake"\n',
        '[[profiles]]\nid = "p"\nkind = "fake"\napi_key = "inline keys are not allowed"\n',
        '[[profiles]]\nid = "p"\nkind = "magic"\n',
        '[[profiles]]\nid = "p"\nkind = "openai_compatible"\nbase_url = "https://x.example"\n',
        '[[profiles]]\nid = "p"\nkind = "fake"\n[[profiles]]\nid = "p"\nkind = "fake"\n',
        'default = "missing"\n[[profiles]]\nid = "p"\nkind = "fake"\n',
        '[[profiles]]\nid = "p"\nkind = "fake"\nfake_script = "nope"\n',
        '[[profiles]]\nid = "p"\nkind = "fake"\ntimeouts = { total = 0 }\n',
        '[[profiles]]\nid = "p"\nkind = "fake"\ntoken_limit_field = "max_whatever"\n',
        "this is = not toml [",
    ],
)
def test_invalid_files_are_refused(tmp_path: Path, body: str) -> None:
    with pytest.raises(ProviderConfigError):
        load(providers_file(tmp_path, body))


def test_secret_never_prints_itself() -> None:
    secret = Secret(CANARY_KEY)
    assert CANARY_KEY not in repr(secret) and CANARY_KEY not in f"{secret}"


def test_log_redaction_filter_removes_registered_keys(caplog: pytest.LogCaptureFixture) -> None:
    secret = Secret(CANARY_KEY)
    REDACTION.register(secret)
    logger = logging.getLogger("aura_server.test_redaction")
    logger.addFilter(REDACTION)
    try:
        with caplog.at_level(logging.INFO, logger="aura_server.test_redaction"):
            logger.info("synthetic upstream said %s", CANARY_KEY)
        assert CANARY_KEY not in caplog.text
        assert "[redacted]" in caplog.text
    finally:
        logger.removeFilter(REDACTION)


def test_app_start_up_refuses_an_insecure_key_file(tmp_path: Path) -> None:
    key = key_file(tmp_path, 0o644)
    path = providers_file(tmp_path, f'[[profiles]]\nid = "p"\nkind = "fake"\nkey_file = "{key}"\n')
    with pytest.raises(ProviderConfigError):
        create_app(Settings(providers_file=path))


def test_app_start_up_loads_profiles_and_the_key_is_not_served(tmp_path: Path) -> None:
    key = key_file(tmp_path)
    path = providers_file(tmp_path, f'[[profiles]]\nid = "p"\nkind = "fake"\nkey_file = "{key}"\n')
    app = create_app(Settings(providers_file=path))
    assert app.state.providers.default.id == "p"
    with TestClient(app) as client:
        for url in ("/api/health", "/", "/api/providers"):
            assert CANARY_KEY not in client.get(url).text


def test_committed_development_profile_is_fake_only_and_keyless() -> None:
    """`deploy/dev/providers.toml` (O-11 development backend) may only ever configure the fake provider."""
    path = Path(__file__).parents[2] / "deploy" / "dev" / "providers.toml"
    registry = load(path)
    assert registry.profiles and all(p.kind == "fake" and p.key is None for p in registry.profiles)
    assert {p.fake_script for p in registry.profiles} == {"default", "slow", "lease_probe"}
    default = registry.default
    assert default is not None and default.id == "synthetic"  # the probe is selected only for the M1-9 run
