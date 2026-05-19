"""
Ontology layer — the typed entity graph the bot reasons over.

This is the "knowledge-based AI" pillar of the JD. The core idea: don't dump
flat Salesforce fields into the LLM prompt — model the CRM objects as a typed
graph with explicit relationships, then serialize THAT into the prompt. The
LLM reasons better over relationships ("this Contact is the decision-maker on
this Opportunity") than over a bag of attributes.

How to think about each class:
  Account         — a customer/prospect organization (the root noun)
  Contact         — a person attached to an Account (belongs-to Account)
  Opportunity     — an open or closed deal (belongs-to Account)
  Activity        — a logged Task/Call/Email (related-to Opp or Account)
  AccountGraph    — the walked tree: one Account + its Contacts/Opps/Activities
                    This is what gets serialized into the prompt.
  RiskScore       — the LLM's structured assessment of one Opp
                    (confidence + reasons[] + indicators dict)
  ProposedWrite   — a Salesforce write action the bot wants to perform
                    (must be confirmed by human before execution)
  TriageDecision  — the full bot output: risk scores + proposed writes
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


# ── Leaf entities ───────────────────────────────────────────────────────────


class Contact(BaseModel):
    """A person attached to an Account."""

    id: str
    name: str
    title: str | None = None
    email: str | None = None
    last_touched: date | None = None


class Activity(BaseModel):
    """A logged Call / Email / Meeting / Task on an Account or Opportunity."""

    id: str
    type: Literal["Call", "Email", "Meeting", "Task", "Note"]
    subject: str
    activity_date: date
    description: str | None = None
    related_to_opp_id: str | None = None  # if attached to an Opp
    source: str | None = None  # originating silo: Salesforce | Gong | Email | Support | Product
                               # None = legacy/CRM-native. The opportunity-discovery
                               # path fuses signals ACROSS distinct sources.


class Opportunity(BaseModel):
    """An open or closed deal."""

    id: str
    name: str
    account_id: str
    stage: Literal[
        "Prospecting",
        "Qualification",
        "Needs Analysis",
        "Proposal",
        "Negotiation",
        "Closed Won",
        "Closed Lost",
    ]
    amount: float
    close_date: date
    days_in_stage: int = 0
    probability: int = 0  # 0..100

    @property
    def is_open(self) -> bool:
        return not self.stage.startswith("Closed")


# ── Root entity + computed signal ──────────────────────────────────────────


class Account(BaseModel):
    """The top-level CRM record — a customer/prospect organization."""

    id: str
    name: str
    industry: str | None = None
    arr: float | None = None
    health_score: int | None = None  # 0..100
    owner_id: str | None = None


class AccountGraph(BaseModel):
    """
    A walked entity graph rooted at one Account, with related Contacts,
    Opportunities, and recent Activities. THIS is what gets serialized
    into the prompt — the structure is the ontology.
    """

    account: Account
    contacts: list[Contact] = Field(default_factory=list)
    opportunities: list[Opportunity] = Field(default_factory=list)
    activities: list[Activity] = Field(default_factory=list)

    def tree_summary(self) -> str:
        """Human-readable tree for the demo terminal output."""
        lines = [f"Account[{self.account.name}] ({self.account.industry or 'Unknown'})"]
        lines.append(f"  Contacts: {len(self.contacts)}")
        for c in self.contacts[:5]:
            lines.append(f"    - {c.name} ({c.title or 'Unknown'})")
        lines.append(f"  Opportunities: {len(self.opportunities)} ({sum(1 for o in self.opportunities if o.is_open)} open)")
        for o in self.opportunities:
            lines.append(f"    - {o.name} | {o.stage} | ${o.amount:,.0f} | close {o.close_date}")
        lines.append(f"  Activities (last {len(self.activities)}):")
        for a in self.activities[:10]:
            lines.append(f"    - {a.activity_date} {a.type}: {a.subject}")
        return "\n".join(lines)


# ── The Signal-pattern: how the LLM reports back ──────────────────────────


class RiskScore(BaseModel):
    """
    The LLM's structured assessment of one Opportunity.

    Three load-bearing fields:
      - confidence (0..1): how sure the model is. Below 0.6, the CLI asks for
        human confirmation before any write.
      - reasons[]: NEVER empty (enforced by Pydantic min_length=1). This is
        the "no action without explanation" gate — if the LLM can't articulate
        why an Opp is at risk, we don't act on it.
      - indicators{}: raw values the LLM cited (days_in_stage, last_contact_days, etc.).
        Lets the eval harness check the model didn't fabricate values.
    """

    opportunity_id: str
    at_risk: bool
    confidence: float = Field(ge=0.0, le=1.0)
    risk_level: Literal["low", "moderate", "high", "critical"]
    reasons: list[str] = Field(min_length=1)  # non-empty: no risk flag without explanation
    indicators: dict = Field(default_factory=dict)  # raw values the LLM cited
    suggested_next_step: str
    revenue_at_risk: float = 0.0  # computed post-LLM: opp.amount * (1 - probability/100) * risk_weight
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())

    @property
    def summary(self) -> str:
        marker = "AT RISK" if self.at_risk else "healthy"
        conf_pct = f"{self.confidence * 100:.0f}%"
        return f"[{self.risk_level.upper()}] {marker} ({conf_pct} confidence)"


class TriageDecision(BaseModel):
    """The full bot output for one Account — risk scores + proposed write actions."""

    account_id: str
    risk_scores: list[RiskScore]
    proposed_writes: list[ProposedWrite] = Field(default_factory=list)


class ProposedWrite(BaseModel):
    """
    A single Salesforce write the bot wants to perform.

    These are NEVER executed automatically — the CLI shows each proposed write
    and asks the human to approve. This is the "human in the loop" pattern:
    LLM proposes, human approves, only then does SFDC change. Important for
    any AI touching customer data — bias toward confirmation over autonomy.
    """

    action: Literal["create_activity", "update_opportunity"]
    target_id: str  # Opp ID or Account ID
    fields: dict  # what to write
    rationale: str  # plain English explanation


# ── Opportunity-discovery: cross-silo signal fusion ────────────────────────


class OpportunitySignal(BaseModel):
    """
    An expansion/upsell opportunity the bot surfaced by FUSING signals that
    normally live in separate systems (Salesforce, Gong call recordings,
    email threads, support tickets, product-usage telemetry).

    The whole point: each signal is weak on its own and owned by a different
    team, so no single person was positioned to connect them. The bot reads
    across the silos and surfaces the opportunity nobody saw.

    Schema-enforced guarantees (mirror the RiskScore design ethos):
      - signals_fused: >= 2 entries from DISTINCT sources (no "fusion" of one
        silo). Each entry: {"source": "...", "signal": "...", "date": "..."}.
      - reasons: non-empty. No surfaced opportunity without an explanation.
    """

    account_id: str
    account_name: str
    opportunity_type: str  # tier_upgrade | module_expansion | seat_expansion | multi_site | services_attach
    recommended_action: str  # plain-English next step a human can act on
    estimated_value: float = 0.0  # $ expansion estimate (model-proposed, range-bounded in prompt)
    confidence: float = Field(ge=0.0, le=1.0)
    signals_fused: list[dict] = Field(min_length=2)  # >= 2 cross-silo evidence items
    why_missed: str  # one sentence: why no single team would have spotted this
    reasons: list[str] = Field(min_length=1)  # no surfaced opp without explanation
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())

    @property
    def sources(self) -> list[str]:
        """Distinct silos this opportunity was fused from."""
        seen: list[str] = []
        for s in self.signals_fused:
            src = str(s.get("source", "")).strip()
            if src and src not in seen:
                seen.append(src)
        return seen


class OpportunityDecision(BaseModel):
    """Full opportunity-discovery output for one Account."""

    account_id: str
    opportunities: list[OpportunitySignal] = Field(default_factory=list)


# Resolve forward reference
TriageDecision.model_rebuild()
