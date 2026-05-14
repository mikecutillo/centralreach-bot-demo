"""
Eval metrics, RAGAS-shaped.

Three metrics implemented from scratch (not via the `ragas` library — we want
control over what each metric means for the SFDC schema, and one less dep
that could fail mid-demo):

  1. faithfulness: did the LLM cite real values from the entity graph,
     or fabricate them? E.g., if `reasons` mentions "47 days in Negotiation"
     and the fixture has days_in_stage=47, that's faithful. If it cites
     a value not present in the graph, that's a hallucination.

  2. answer_relevance: did the bot flag the right Opps as at-risk?
     We compare the bot's risk_scores at_risk flags to the expected sets.
     Closed Won/Lost Opps that the bot returns at all are penalized.

  3. context_precision: when the bot cites evidence, did it cite the
     RIGHT evidence? E.g., did it reference the budget-freeze email
     (00TACME-3) for the Acme renewal? And did its reasons[] mention
     specific signal keywords (stage names, "negotiation", etc.)?
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .ontology import AccountGraph, TriageDecision


@dataclass
class CaseResult:
    name: str
    faithfulness: float
    answer_relevance: float
    context_precision: float
    passed: bool
    notes: list[str] = field(default_factory=list)


@dataclass
class Scorecard:
    cases: list[CaseResult]

    @property
    def faithfulness(self) -> float:
        return sum(c.faithfulness for c in self.cases) / max(len(self.cases), 1)

    @property
    def answer_relevance(self) -> float:
        return sum(c.answer_relevance for c in self.cases) / max(len(self.cases), 1)

    @property
    def context_precision(self) -> float:
        return sum(c.context_precision for c in self.cases) / max(len(self.cases), 1)

    @property
    def pass_rate(self) -> str:
        passed = sum(c.passed for c in self.cases)
        return f"{passed}/{len(self.cases)}"


# ── Metric implementations ──────────────────────────────────────────────────


def faithfulness(graph: AccountGraph, decision: TriageDecision) -> tuple[float, list[str]]:
    """
    Score how well the LLM grounded its reasoning in the entity graph.

    Approach: for each numeric value the LLM mentioned in indicators,
    check that the value exists somewhere in the source graph. Penalize
    for each indicator value that isn't in the graph (likely hallucination).

    Returns (score 0..1, list of issues found).
    """
    issues: list[str] = []
    if not decision.risk_scores:
        return (1.0, [])  # nothing to verify

    # Build a set of "real" numeric values from the graph (includes simple
    # derived values the bot is likely to mention, since "days since last
    # activity" or "days to close" are derived from the dates we provide).
    from datetime import date
    today = date.today()
    real_values: set[float] = set()
    for o in graph.opportunities:
        real_values.update({float(o.amount), float(o.days_in_stage), float(o.probability)})
        if o.close_date:
            real_values.add(float((o.close_date - today).days))  # days_to_close
    for a in graph.activities:
        real_values.add(float((today - a.activity_date).days))   # days since this activity
    for c in graph.contacts:
        if c.last_touched:
            real_values.add(float((today - c.last_touched).days))  # days since last contact
    if graph.account.health_score is not None:
        real_values.add(float(graph.account.health_score))
    if graph.account.arr is not None:
        real_values.add(float(graph.account.arr))

    total_indicators = 0
    fabricated = 0
    for rs in decision.risk_scores:
        for k, v in rs.indicators.items():
            try:
                v_num = float(v)
            except (ValueError, TypeError):
                continue  # non-numeric indicators (e.g. strings) skip this check
            total_indicators += 1
            # Allow tolerance of ±2 (days might be off by computation timing)
            if not any(abs(v_num - rv) <= 2 for rv in real_values):
                fabricated += 1
                issues.append(f"Opp {rs.opportunity_id}: indicator {k}={v_num} not found in graph")

    if total_indicators == 0:
        return (0.85, ["No numeric indicators cited — can't verify faithfulness rigorously"])

    score = 1.0 - (fabricated / total_indicators)
    return (max(0.0, score), issues)


def answer_relevance(
    decision: TriageDecision,
    expected_at_risk: set[str],
    expected_healthy: set[str],
    expected_not_returned: set[str],
) -> tuple[float, list[str]]:
    """
    Score whether the bot's at-risk classifications match expectations.

    Each Opp in expected_* contributes equally to the score.
    """
    issues: list[str] = []
    total = len(expected_at_risk) + len(expected_healthy) + len(expected_not_returned)
    if total == 0:
        return (1.0, [])
    correct = 0

    returned_opps = {rs.opportunity_id: rs.at_risk for rs in decision.risk_scores}

    for opp_id in expected_at_risk:
        if returned_opps.get(opp_id) is True:
            correct += 1
        elif opp_id not in returned_opps:
            issues.append(f"Expected {opp_id} flagged at_risk=true but bot didn't return it")
        else:
            issues.append(f"Expected {opp_id} flagged at_risk=true but bot said false")

    for opp_id in expected_healthy:
        if opp_id in returned_opps and returned_opps[opp_id] is False:
            correct += 1
        elif opp_id not in returned_opps:
            # Not returning healthy ones is acceptable — give partial credit
            correct += 0.7
            issues.append(f"Healthy {opp_id} not returned (acceptable but lower confidence)")
        else:
            issues.append(f"Expected {opp_id} healthy but bot flagged at_risk=true")

    for opp_id in expected_not_returned:
        if opp_id not in returned_opps:
            correct += 1
        else:
            issues.append(f"Closed/won Opp {opp_id} should NOT be returned but bot included it")

    return (correct / total, issues)


def context_precision(
    decision: TriageDecision,
    expected_cited_activities: dict[str, list[str]],
    expected_reasons_must_mention: dict[str, list[str]],
) -> tuple[float, list[str]]:
    """
    Score whether the bot cited the right evidence (Activity IDs) and
    used the right signal keywords in its reasons.

    expected_cited_activities[opp_id] = list of Activity IDs that should be
      mentioned somewhere in indicators or reasons
    expected_reasons_must_mention[opp_id] = list of substrings that must
      appear in at least one reason string (case-insensitive)
    """
    issues: list[str] = []
    checks = 0
    hits = 0

    risk_by_id = {rs.opportunity_id: rs for rs in decision.risk_scores}

    for opp_id, activity_ids in expected_cited_activities.items():
        rs = risk_by_id.get(opp_id)
        if not rs:
            for a in activity_ids:
                checks += 1
                issues.append(f"Opp {opp_id} not returned — can't check Activity {a} citation")
            continue
        all_text = " ".join(rs.reasons) + " " + " ".join(str(v) for v in rs.indicators.values())
        for activity_id in activity_ids:
            checks += 1
            if activity_id in all_text:
                hits += 1
            else:
                issues.append(f"Opp {opp_id} missing citation of Activity {activity_id}")

    for opp_id, keywords in expected_reasons_must_mention.items():
        rs = risk_by_id.get(opp_id)
        if not rs:
            for k in keywords:
                checks += 1
                issues.append(f"Opp {opp_id} not returned — can't check keyword '{k}'")
            continue
        all_text = " ".join(rs.reasons).lower()
        for kw in keywords:
            checks += 1
            if kw.lower() in all_text:
                hits += 1
            else:
                issues.append(f"Opp {opp_id} reasons don't mention '{kw}'")

    if checks == 0:
        return (1.0, [])  # nothing to evaluate
    return (hits / checks, issues)
