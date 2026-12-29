"""Model construction and key export, without calling any provider."""

import os

import pytest

from ric.models import build_chat_model, provider_of
from ric.settings import Settings, export_env


def test_provider_of():
    assert provider_of("groq:openai/gpt-oss-20b") == "groq"


def test_unknown_provider_is_rejected():
    # Only free-tier providers have a configured rate limit; anything else fails fast.
    with pytest.raises(ValueError, match="free-tier"):
        build_chat_model("anthropic:some-model")


def test_build_sets_rate_limiter_and_retries(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    model = build_chat_model("groq:openai/gpt-oss-20b")
    assert model.rate_limiter is not None
    assert model.max_retries == 3


def test_export_env_copies_keys_and_gates_tracing(monkeypatch):
    for name in ("GOOGLE_API_KEY", "LANGSMITH_API_KEY", "LANGSMITH_TRACING"):
        monkeypatch.delenv(name, raising=False)
    export_env(Settings(_env_file=None, google_api_key="g-key", langsmith_tracing=True))
    assert os.environ["GOOGLE_API_KEY"] == "g-key"
    assert os.environ["LANGSMITH_TRACING"] == "false"  # no LangSmith key, so no tracing


def test_export_env_does_not_override_existing(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "from-shell")
    export_env(Settings(_env_file=None, google_api_key="from-dotenv"))
    assert os.environ["GOOGLE_API_KEY"] == "from-shell"


def test_local_ollama_model_gets_context_window_and_no_rate_limiter():
    model = build_chat_model("ollama:llama3.2:3b")  # builds without contacting the server
    assert model.model == "llama3.2:3b"
    assert model.num_ctx == 12_288 and model.reasoning is False
    assert model.num_predict == 2_048  # no runaway generation
    assert model.rate_limiter is None
