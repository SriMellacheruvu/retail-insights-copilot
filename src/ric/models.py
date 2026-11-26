"""Build chat models from "<provider>:<model>" specs, paced for free-tier rate limits.

Only free-tier models are used in this project, so every provider gets a client-side rate
limiter set below its free-tier requests-per-minute. Waiting is cheaper than a 429 retry
storm, and it keeps latency measurements free of retry noise.
"""

from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

# Requests per second, set with headroom under each provider's free-tier RPM. Limits are per
# project or org, not per model, so one limiter per provider is shared by all roles.
FREE_TIER_RPS = {
    "google_genai": 8 / 60,  # Gemini free tier: ~10 RPM on Flash models
    "groq": 24 / 60,  # Groq free plan: 30 RPM
    "openrouter": 16 / 60,  # OpenRouter ":free" models: 20 RPM
}
REQUEST_TIMEOUT_S = 90.0
MAX_RETRIES = 3


def provider_of(spec: str) -> str:
    """'groq:openai/gpt-oss-20b' -> 'groq'."""
    return spec.partition(":")[0]


@lru_cache
def _rate_limiter(provider: str) -> InMemoryRateLimiter:
    """One shared limiter per provider for the whole process."""
    if provider not in FREE_TIER_RPS:
        raise ValueError(f"no free-tier rate limit configured for provider {provider!r}")
    return InMemoryRateLimiter(requests_per_second=FREE_TIER_RPS[provider], max_bucket_size=1)


def build_chat_model(spec: str, temperature: float = 0.0) -> BaseChatModel:
    """Create the chat model for a role. Changing models is a config change only."""
    return init_chat_model(
        spec,
        temperature=temperature,
        rate_limiter=_rate_limiter(provider_of(spec)),
        max_retries=MAX_RETRIES,
        timeout=REQUEST_TIMEOUT_S,
    )
