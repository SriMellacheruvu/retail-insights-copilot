"""Arm C's two routers: an LLM router (Arm C) and a keyword-rule router (Arm C_kw).

Comparing them separates routing quality from specialization. The keyword rules are kept
generic on purpose: no company, state or city names, because eval questions use some and
listing them would tune C_kw to the test. Questions the rules cannot place go to both
specialists, who can refuse or ask for clarification themselves.
"""

import re

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ric.agent_loop import invoke_structured
from ric.schemas import AgentTrace, Route, RouterDecision

ROUTER_PROMPT = """You are the router for a team of data specialists. Choose who answers.

Specialists:
- retail_sales: U.S. Census Monthly Retail Trade, monthly sales in millions of dollars by \
kind of business (grocery stores, restaurants, gasoline stations, nonstore retailers, totals).
- price_inflation: BLS consumer price indexes (CPI-U: all items, food, food at home, food \
away from home and food groups) and average prices of items such as eggs, milk and gasoline.

Rules:
- Both specialists for questions that combine sales and prices, such as real (inflation-\
adjusted) sales growth or sales growth compared with inflation.
- Only out_of_scope when neither dataset could answer: individual companies, states or \
cities, forecasts, or topics outside retail sales and consumer prices.
- A vague question about one area still goes to that specialist; it will ask the user to \
clarify."""

RETAIL_WORDS = r"\b(sales|stores?|retail\w*|dealers?|restaurants?|shopping|spending)\b"
PRICE_WORDS = r"\b(prices?|inflation|cpi|costs?|expensive|cheap\w*|index)\b"
FORECAST_WORDS = r"\b(forecast\w*|predict\w*|next (year|month|quarter)|will (be|grow|rise|fall))\b"
DOMAINS: list[Route] = ["retail_sales", "price_inflation"]


def keyword_route(question: str) -> RouterDecision:
    """Arm C_kw: route by word lists. No model call, so it costs nothing and never fails."""
    text = question.lower()
    if re.search(FORECAST_WORDS, text):
        return RouterDecision(routes=["out_of_scope"], confidence=1.0, rationale="forecast words")
    routes: list[Route] = []
    if re.search(RETAIL_WORDS, text):
        routes.append("retail_sales")
    if re.search(PRICE_WORDS, text):
        routes.append("price_inflation")
    rationale = "matched " + " and ".join(routes) if routes else "no match: ask both"
    return RouterDecision(routes=routes or DOMAINS, confidence=1.0, rationale=rationale)


def normalize(decision: RouterDecision) -> RouterDecision:
    """Drop duplicates, and drop out_of_scope when a specialist was also chosen: if any
    specialist might answer, let it decide rather than refusing up front."""
    routes = list(dict.fromkeys(decision.routes))
    if len(routes) > 1 and "out_of_scope" in routes:
        routes.remove("out_of_scope")
    return decision.model_copy(update={"routes": routes})


def llm_route(
    model: BaseChatModel, question: str, config: dict
) -> tuple[RouterDecision, AgentTrace]:
    """Arm C: ask the model. If it cannot produce a valid decision within the repair limit,
    fall back to both specialists and record the error (counted, not hidden)."""
    messages = [SystemMessage(ROUTER_PROMPT), HumanMessage(f"Question: {question}")]
    decision, repairs, error = invoke_structured(model, RouterDecision, messages, config)
    if decision is None:
        decision = RouterDecision(routes=DOMAINS, confidence=0.0, rationale=f"fallback: {error}")
    return normalize(decision), AgentTrace(name="router", repairs=repairs, error=error)
