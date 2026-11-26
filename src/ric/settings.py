"""Project settings, read from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Model specs use the form "<provider>:<model>"."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Provisional defaults; the real defaults are chosen by `make smoke` (see docs/models.md).
    router_model: str = "google_genai:gemini-flash-lite-latest"
    analyst_model: str = "google_genai:gemini-flash-latest"
    single_agent_model: str = "google_genai:gemini-flash-latest"
    judge_model: str = "google_genai:gemini-flash-latest"

    db_path: Path = Path("data/retail.duckdb")
    raw_dir: Path = Path("data/raw")
    # Optional. Without it BLS allows 25 requests/day; ingest needs 2 and caches the responses.
    bls_api_key: str | None = None
    langsmith_project: str = "retail-insights-copilot"

    dev_cache: bool = Field(default=False, description="Dev-only; forced off for evals.")
    run_token_budget: int = Field(default=60_000, gt=0)
    temperature: float = 0.0

    sql_row_limit: int = Field(default=200, gt=0)
    sql_timeout_seconds: float = Field(default=10.0, gt=0)

    @field_validator("router_model", "analyst_model", "single_agent_model", "judge_model")
    @classmethod
    def check_model_spec(cls, value: str) -> str:
        """Fail at startup, not mid-run, if a model spec is missing its provider."""
        provider, _, model = value.partition(":")
        if not provider or not model:
            raise ValueError(f"model spec must look like 'provider:model', got {value!r}")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, loaded once per process."""
    return Settings()
