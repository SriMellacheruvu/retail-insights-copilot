"""A scripted chat model for testing arms offline: it replays fixed replies in order."""

from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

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


class ByRoleModel(BaseChatModel):
    """Replies by role, found in the system prompt. Arm C's specialists run in parallel, so
    one shared script could be consumed in either order; one script per role cannot."""

    scripts: dict[str, list[AIMessage]]  # text in the system prompt -> replies, in order

    @property
    def _llm_type(self) -> str:
        return "by-role-fake"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        system = next((m.content for m in messages if m.type == "system"), "")
        role = next(key for key in self.scripts if key in system)
        return ChatResult(generations=[ChatGeneration(message=self.scripts[role].pop(0))])


ROUTER, RETAIL, PRICES, SYNTH = "You are the router", "RETAIL SALES", "PRICES specialist", "SYNTH"
