"""Build chat models from "<provider>:<model>" specs, paced for free-tier rate limits.

Only free models are used in this project. Cloud free tiers get a client-side rate limiter
set below their requests-per-minute: waiting is cheaper than a 429 retry storm. Local Ollama
models have no quota, so they get no limiter, but they need an explicit context window.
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

# Local models (Ollama on this machine). Ollama silently truncates prompts longer than the
# context window, and Arm A calls use about 3-8K tokens, so it is set explicitly. 12K fits
# an 8 GB Mac; 16K pushed qwen3:4b partly onto the CPU. Thinking is turned off so the
# model spends its time on the answer (some models ignore this; the smoke test shows it).
LOCAL_PROVIDERS = {"ollama"}
LOCAL_CONTEXT_TOKENS = 12_288
LOCAL_TIMEOUT_S = 600.0  # a cold model load plus a long prompt can take minutes
# Ollama has no default output cap. Under forced JSON output, llama3.2:3b once generated
# 14K tokens for a 60-token answer. 2K is far above any real answer here.
LOCAL_MAX_OUTPUT_TOKENS = 2_048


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
    if provider_of(spec) in LOCAL_PROVIDERS:
        # ChatOllama has no timeout or max_retries fields; the timeout goes to its HTTP client.
        return init_chat_model(
            spec,
            temperature=temperature,
            num_ctx=LOCAL_CONTEXT_TOKENS,
            num_predict=LOCAL_MAX_OUTPUT_TOKENS,
            reasoning=False,
            client_kwargs={"timeout": LOCAL_TIMEOUT_S},
        )
    return init_chat_model(
        spec,
        temperature=temperature,
        rate_limiter=_rate_limiter(provider_of(spec)),
        max_retries=MAX_RETRIES,
        timeout=REQUEST_TIMEOUT_S,
    )
