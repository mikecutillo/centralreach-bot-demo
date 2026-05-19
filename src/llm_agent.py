"""
LLM agent — wraps the Anthropic SDK with structured-output validation.

What this module does:
  1. AnthropicProvider — thin wrapper around the anthropic client.
     Sends (system, user) -> returns the model's text response.
  2. TriageAgent — the bot's brain:
     a. Takes an AccountGraph (the typed entity tree)
     b. Builds an ontology-shaped prompt walking the graph
     c. Calls the LLM
     d. Parses + validates the JSON response against Pydantic
     e. Returns a TriageDecision with risk scores + proposed writes

The LLMProvider Protocol is a small but important design choice: the agent
depends on the *interface* (.complete(system, user)), not the concrete
Anthropic client. Swapping in OpenAI or HuggingFace later means writing one
new class with a .complete() method — no other changes.

JSON parsing has 3 fallback strategies because LLMs sometimes wrap JSON in
prose or markdown fences. Production code should NEVER assume the LLM
returned exactly what you asked for.
"""

from __future__ import annotations

import json
import os
import re
from typing import Literal, Protocol

import anthropic
from pydantic import ValidationError

from .ontology import (
    AccountGraph,
    OpportunityDecision,
    OpportunitySignal,
    ProposedWrite,
    RiskScore,
    TriageDecision,
)
from .prompts import (
    FEW_SHOT_SYSTEM_PROMPT,
    OPPORTUNITY_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_opportunity_prompt,
    build_triage_prompt,
)


# Risk-level → weight used when computing revenue_at_risk.
# Frames the LLM's qualitative output as a $ exposure figure.
RISK_WEIGHTS: dict[str, float] = {
    "low": 0.10,
    "moderate": 0.30,
    "high": 0.60,
    "critical": 0.85,
}


DEFAULT_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")


class LLMProvider(Protocol):
    """Thin interface — swap providers by implementing this."""

    def complete(self, system: str, user: str, max_tokens: int = 2000) -> str: ...


class AnthropicProvider:
    """Default provider — Claude via Anthropic SDK."""

    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
        self.model = model

    def complete(self, system: str, user: str, max_tokens: int = 2000) -> str:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        # Extract text from the response
        parts = [b.text for b in resp.content if hasattr(b, "text")]
        return "".join(parts)


class TriageAgent:
    """
    The triage bot. Orchestrates: read graph -> build prompt -> call LLM
    -> validate structured output -> return TriageDecision.

    Validation enforces two safety rails:
      1. RiskScore.reasons[] must be non-empty (Pydantic min_length=1)
         No flagging an Opp at risk without saying WHY.
      2. confidence_threshold (0.6 default) gates auto-write behavior in the CLI.
         Below threshold = human confirmation required before any SFDC change.
    """

    def __init__(
        self,
        provider: LLMProvider | None = None,
        confidence_threshold: float = 0.6,
        mode: Literal["zero-shot", "few-shot"] = "zero-shot",
    ) -> None:
        self.provider = provider or AnthropicProvider()
        self.confidence_threshold = confidence_threshold
        self.mode = mode

    def triage(self, graph: AccountGraph) -> TriageDecision:
        """Run the full triage flow on one Account graph."""
        user_prompt = build_triage_prompt(graph)
        system_prompt = FEW_SHOT_SYSTEM_PROMPT if self.mode == "few-shot" else SYSTEM_PROMPT
        raw = self.provider.complete(system_prompt, user_prompt, max_tokens=4000)
        parsed = _parse_json_with_fallback(raw)

        # Validate via Pydantic — rejects empty reasons[], bad enums, missing fields
        try:
            risk_scores = [RiskScore(**r) for r in parsed.get("risk_scores", [])]
            proposed_writes = [ProposedWrite(**w) for w in parsed.get("proposed_writes", [])]
        except ValidationError as e:
            raise ValueError(f"LLM output failed schema validation: {e}") from e

        # Post-process: compute revenue_at_risk for each flagged Opp.
        # Frames qualitative risk as a $ exposure number — same field flows into
        # SFDC custom field, forecast roll-ups, and dashboard widgets.
        opp_by_id = {o.id: o for o in graph.opportunities}
        for rs in risk_scores:
            opp = opp_by_id.get(rs.opportunity_id)
            if opp and rs.at_risk:
                weight = RISK_WEIGHTS.get(rs.risk_level, 0.5)
                gap_to_close = 1.0 - (opp.probability / 100.0)
                rs.revenue_at_risk = round(opp.amount * gap_to_close * weight, 2)

        return TriageDecision(
            account_id=graph.account.id,
            risk_scores=risk_scores,
            proposed_writes=proposed_writes,
        )


def _parse_json_with_fallback(text: str) -> dict:
    """
    Try to parse JSON from the LLM output. Falls through several strategies,
    mirroring scripts/financial-scan.py:254-258.

    1. Direct json.loads()
    2. Strip markdown code fences if present
    3. Regex-extract first {...} block
    4. Raise — caller decides whether to retry the LLM with a stricter reminder
    """
    text = text.strip()

    # Strategy 1: direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strategy 2: strip ```json ... ``` fences (greedy to handle nested braces)
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except json.JSONDecodeError:
            pass

    # Strategy 3: greedy {...} extraction (first { to last })
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        try:
            return json.loads(text[first_brace:last_brace + 1])
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not parse JSON from LLM output. First 200 chars:\n{text[:200]}")


class OpportunityAgent:
    """
    Cross-silo opportunity discovery. Same provider + JSON-parse machinery as
    TriageAgent, different prompt and output contract.

    Integrity guard: an opportunity is kept only if signals_fused spans >= 2
    DISTINCT sources. Pydantic enforces >= 2 entries; this enforces they came
    from different silos — "fusing" one silo with itself isn't fusion. Same
    ethos as RiskScore's non-empty reasons[]: the schema encodes the principle.
    """

    def __init__(self, provider: LLMProvider | None = None) -> None:
        self.provider = provider or AnthropicProvider()

    def discover(self, graph: AccountGraph) -> OpportunityDecision:
        user_prompt = build_opportunity_prompt(graph)
        raw = self.provider.complete(
            OPPORTUNITY_SYSTEM_PROMPT, user_prompt, max_tokens=4000
        )
        parsed = _parse_json_with_fallback(raw)

        kept: list[OpportunitySignal] = []
        for o in parsed.get("opportunities", []):
            try:
                sig = OpportunitySignal(**o)
            except ValidationError as e:
                raise ValueError(
                    f"Opportunity output failed schema validation: {e}"
                ) from e
            # Hard integrity gate: must fuse >= 2 DISTINCT sources.
            if len(sig.sources) >= 2:
                kept.append(sig)

        return OpportunityDecision(
            account_id=graph.account.id, opportunities=kept
        )
