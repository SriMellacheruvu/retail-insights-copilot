"""A scripted chat model for testing arms offline: it replays fixed replies in order."""

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from ric.settings import Settings

USAGE = {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
VALID = {
    "answer": "Grocery sales were 76,009.",
    "value": 76009.0,
    "sql": "SELECT max(sales_musd) FROM mrts_sales",
    "rows_summary": "one row",
}
QUERY = {"query": "SELECT max(sales_musd) FROM mrts_sales", "purpose": "x"}  # returns 76009


class ScriptedModel(GenericFakeChatModel):
    """Replays fixed messages; tool binding is a no-op because the replies are scripted."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(name: str, args: dict, call_id: str = "1") -> AIMessage:
    """A reply that calls one tool (run_sql, or a schema name for structured output)."""
    return AIMessage(
        "", tool_calls=[{"name": name, "args": args, "id": call_id}], usage_metadata=USAGE
    )


def scripted(*replies: AIMessage) -> ScriptedModel:
    return ScriptedModel(messages=iter(replies))


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)
