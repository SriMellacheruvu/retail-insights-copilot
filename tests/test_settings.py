"""Settings load from the environment and reject malformed model specs."""

import pytest
from pydantic import ValidationError

from ric.settings import Settings


def test_env_overrides_model(monkeypatch):
    monkeypatch.setenv("ROUTER_MODEL", "groq:openai/gpt-oss-20b")
    settings = Settings(_env_file=None)
    assert settings.router_model == "groq:openai/gpt-oss-20b"


def test_model_spec_needs_provider(monkeypatch):
    monkeypatch.setenv("ANALYST_MODEL", "gpt-oss-20b")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_dev_cache_off_by_default(monkeypatch):
    monkeypatch.delenv("DEV_CACHE", raising=False)
    assert Settings(_env_file=None).dev_cache is False
