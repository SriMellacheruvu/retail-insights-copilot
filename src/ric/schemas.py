"""Pydantic models for every boundary: agent outputs, tool I/O, run metadata, eval rows.

Field descriptions are not just documentation: they are sent to the model as part of the
structured-output schema, so write them as instructions.

Graph state for Arm C is a TypedDict whose values are these Pydantic models (see the end).
"""

import operator
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, Field, model_validator

Route = Literal["retail_sales", "price_inflation", "out_of_scope"]
ExpectedBehavior = Literal["answer", "clarify", "refuse"]
Arm = Literal["A", "B", "C", "C_kw"]  # C_kw = Arm C with the keyword-rule router


# --- Agent outputs -------------------------------------------------------------------------


class RouterDecision(BaseModel):
    """Which specialist(s) should answer the question."""

    routes: list[Route] = Field(
        min_length=1,
        description=(
            "Specialists needed. 'retail_sales' for Census retail sales questions, "
            "'price_inflation' for CPI or average-price questions, both for questions that "
            "combine them, or only 'out_of_scope' if the data cannot answer it."
        ),
    )
    confidence: float = Field(
        ge=0.0, le=1.0, description="How sure you are about the routes, from 0 to 1."
    )
    rationale: str = Field(description="One sentence explaining the choice.")


class AnalystResult(BaseModel):
    """An analyst's answer to a data question, with the evidence behind it."""

    behavior: ExpectedBehavior = Field(
        default="answer",
        description=(
            "'answer' if the data answers the question. 'clarify' if the question is too "
            "ambiguous to answer (then put one clarifying question in `answer`). 'refuse' if "
            "the data cannot answer it, e.g. a company, a state, a forecast or a month that "
            "was not published (then explain why in `answer` and leave `value` null)."
        ),
    )
    answer: str = Field(description="Plain-language answer, one to three sentences.")
    value: float | None = Field(
        default=None,
        description=(
            "The single headline number that answers the question, as a plain number "
            "(e.g. 4.2 for 4.2%). Null if the question has no single numeric answer."
        ),
    )
    unit: str | None = Field(
        default=None,
        description="Unit of `value`, e.g. 'percent', 'millions of dollars', 'index'.",
    )
    sql: str | None = Field(default=None, description="The final SQL query the answer is based on.")
    rows_summary: str = Field(description="Short summary of the rows the query returned.")
    assumptions: list[str] = Field(
        default_factory=list, description="Assumptions made, e.g. which month or series."
    )
    caveats: list[str] = Field(
        default_factory=list, description="Limits of the answer the reader should know about."
    )

    @model_validator(mode="after")
    def _behavior_matches_fields(self) -> "AnalystResult":
        """Guardrail: an answer must cite its SQL; a refusal or clarification has no number.
        A violation goes back to the model through the bounded repair loop."""
        if self.behavior == "answer" and not (self.sql or "").strip():
            raise ValueError("behavior is 'answer' but `sql` is empty: give the final query.")
        if self.behavior != "answer" and self.value is not None:
            raise ValueError(f"behavior is '{self.behavior}', so `value` must be null.")
        return self


class ValidatorVerdict(BaseModel):
    """A check of whether an analyst result actually answers the question correctly."""

    passed: bool = Field(description="True only if the answer is supported by the SQL and rows.")
    issues: list[str] = Field(
        default_factory=list, description="Specific problems found. Empty if passed."
    )


class SynthesizerResult(BaseModel):
    """A combined answer built from several specialists' results."""

    answer: str = Field(description="Plain-language answer combining the specialist results.")
    value: float | None = Field(
        default=None, description="The single headline number, or null if there is none."
    )
    unit: str | None = Field(default=None, description="Unit of `value`.")
    routes_used: list[Route] = Field(description="Which specialists' results were combined.")
    caveats: list[str] = Field(default_factory=list, description="Limits of the combined answer.")


class AgentTrace(BaseModel):
    """What one agent inside an arm did, so per-question totals add up across agents."""

    name: str
    tool_calls: int = 0
    sql_errors: int = 0
    repairs: int = 0
    sql_outputs: list[str] = Field(default_factory=list, description="Raw run_sql results.")
    error: str | None = None


class SpecialistFinding(BaseModel):
    """One Arm C specialist's answer to its part of the question."""

    route: Route
    result: AnalystResult | None = Field(description="None if the specialist fell back.")


class ClarifyingQuestion(BaseModel):
    """Asked instead of answering when the question is too ambiguous to answer safely."""

    question: str = Field(description="One short question to the user.")
    options: list[str] = Field(
        default_factory=list, description="Up to four likely interpretations to choose from."
    )


# --- Tool I/O ------------------------------------------------------------------------------


class SqlQueryArgs(BaseModel):
    """Arguments for the read-only SQL tool."""

    query: str = Field(description="One DuckDB SELECT statement over the allowed tables.")
    purpose: str = Field(description="What this query is meant to find out, in a few words.")


class SqlQueryResult(BaseModel):
    """What the SQL tool returns. On failure, `error` is set and rows are empty."""

    columns: list[str] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    row_count: int = 0
    truncated: bool = Field(default=False, description="True if rows were cut at the row limit.")
    error: str | None = Field(default=None, description="Why the query was rejected or failed.")


# --- Run metadata and eval data ------------------------------------------------------------


class RunMetadata(BaseModel):
    """Attached to every traced run so results can be sliced by agent, model and arm."""

    agent_name: str
    agent_version: str
    model: str
    provider: str
    arm: Arm
    git_sha: str


QuestionCategory = Literal["retail_sales", "prices", "cross_domain", "ambiguous", "out_of_scope"]
Tier = Literal["base", "hard", "holdout"]


class EvalExample(BaseModel):
    """One row of the eval dataset. Expected values come from hand-written SQL only."""

    question_id: str
    question: str
    category: QuestionCategory
    tier: Tier = Field(
        default="base", description="'hard' questions leave resolution and traps to the agent."
    )
    expected_behavior: ExpectedBehavior
    expected_value: float | None = None
    tolerance_pct: float = Field(default=0.5, ge=0.0, description="Relative tolerance, percent.")
    tolerance_abs: float = Field(
        default=0.0, ge=0.0, description="Absolute tolerance in the value's unit; either passes."
    )
    expected_routes: list[Route] = Field(default_factory=list)
    expected_sql_file: str | None = None


class ArmOutput(BaseModel):
    """What every arm returns for one question: the answer plus what it cost to get it."""

    result: AnalystResult
    tool_calls: int = Field(default=0, description="run_sql calls made.")
    sql_errors: int = Field(default=0, description="run_sql calls that returned an error.")
    repairs: int = Field(default=0, description="Structured-output validation retries.")
    fallback: bool = Field(default=False, description="True if the safe fallback was returned.")
    error: str | None = Field(default=None, description="Why the fallback was used.")
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    grounded: bool | None = Field(
        default=None,
        description="True if `value` matches a number a run_sql call returned; None if no value.",
    )
    routes: list[Route] | None = Field(
        default=None, description="Arm C only: the routes the router chose, for routing accuracy."
    )
    validator_passed: bool | None = Field(
        default=None, description="Arm B only: the validator's verdict on the first answer."
    )
    agents: list[AgentTrace] = Field(default_factory=list, description="Per-agent detail.")


# --- Arm C graph state ---------------------------------------------------------------------


class SpecialistTask(TypedDict):
    """What `Send` hands one specialist: the question and which part it owns."""

    question: str
    route: Route


class ArmCState(TypedDict, total=False):
    """Arm C graph state. Parallel specialists append to `findings` and `traces`."""

    question: str
    decision: RouterDecision
    findings: Annotated[list[SpecialistFinding], operator.add]
    traces: Annotated[list[AgentTrace], operator.add]
    final: AnalystResult
