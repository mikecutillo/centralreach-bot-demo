"""
Run TriageAgent over the 30 expanded fixtures and write a flat CSV that
Tableau (or any BI tool) can consume.

One row per Opportunity. Each row carries:
  - Account context (name, industry, arr, health)
  - Opp fields (stage, amount, probability, days_in_stage, close_date)
  - Triage outputs (at_risk, risk_level, confidence, revenue_at_risk, primary_reason, suggested_next_step)

Usage:
    python scripts/export_triage_csv.py                      # writes data/triage-results.csv
    python scripts/export_triage_csv.py --output some.csv    # custom output path
    python scripts/export_triage_csv.py --limit 5            # smoke test (first 5 graphs)

Cost: ~$0.60-0.90 in Anthropic API calls (30 graphs × Sonnet 4.6).
Time: ~3-5 min total (sequential, with retries).
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

from src.llm_agent import TriageAgent  # noqa: E402
from src.ontology import AccountGraph  # noqa: E402
from scripts.expand_fixtures import build_expanded_set  # noqa: E402


CSV_FIELDS = [
    "account_id", "account_name", "account_industry", "account_arr", "account_health_score",
    "opp_id", "opp_name", "opp_stage", "opp_amount", "opp_probability",
    "opp_days_in_stage", "opp_close_date",
    "at_risk", "risk_level", "confidence", "revenue_at_risk",
    "primary_reason", "num_reasons", "suggested_next_step",
    "owner_id",
]


def _row_for_opp(graph: AccountGraph, opp, risk_score) -> dict:
    if risk_score is not None:
        at_risk = risk_score.at_risk
        risk_level = risk_score.risk_level
        confidence = round(risk_score.confidence, 2)
        revenue_at_risk = round(risk_score.revenue_at_risk, 0)
        primary_reason = risk_score.reasons[0] if risk_score.reasons else ""
        num_reasons = len(risk_score.reasons)
        suggested_next_step = risk_score.suggested_next_step
    else:
        # Closed Opp or one the bot didn't score — fill with neutral values.
        at_risk = False
        risk_level = "low"
        confidence = 0.0
        revenue_at_risk = 0.0
        primary_reason = ""
        num_reasons = 0
        suggested_next_step = ""
    return {
        "account_id": graph.account.id,
        "account_name": graph.account.name,
        "account_industry": graph.account.industry or "Unknown",
        "account_arr": int(graph.account.arr or 0),
        "account_health_score": graph.account.health_score or 0,
        "opp_id": opp.id,
        "opp_name": opp.name,
        "opp_stage": opp.stage,
        "opp_amount": int(opp.amount),
        "opp_probability": opp.probability,
        "opp_days_in_stage": opp.days_in_stage,
        "opp_close_date": opp.close_date.isoformat(),
        "at_risk": at_risk,
        "risk_level": risk_level,
        "confidence": confidence,
        "revenue_at_risk": int(revenue_at_risk),
        "primary_reason": primary_reason,
        "num_reasons": num_reasons,
        "suggested_next_step": suggested_next_step,
        "owner_id": graph.account.owner_id or "unassigned",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/triage-results.csv")
    parser.add_argument("--limit", type=int, default=0, help="0 = no limit")
    args = parser.parse_args()

    expanded = build_expanded_set(n_synthetic=25)
    if args.limit > 0:
        expanded = expanded[: args.limit]

    agent = TriageAgent()
    rows: list[dict] = []

    print(f"Triaging {len(expanded)} accounts (Sonnet 4.6; expect 5-10s each)…")
    t_start = time.time()
    for i, (label, graph) in enumerate(expanded, start=1):
        t0 = time.time()
        try:
            decision = agent.triage(graph)
        except Exception as e:
            print(f"  [{i:>2}/{len(expanded)}]  FAILED  {label}: {e}")
            continue
        rs_by_opp = {rs.opportunity_id: rs for rs in decision.risk_scores}
        for opp in graph.opportunities:
            rows.append(_row_for_opp(graph, opp, rs_by_opp.get(opp.id)))
        n_flagged = sum(1 for rs in decision.risk_scores if rs.at_risk)
        n_open = sum(1 for o in graph.opportunities if o.is_open)
        print(f"  [{i:>2}/{len(expanded)}]  {label:<40}  open={n_open}  flagged={n_flagged}  ({time.time() - t0:.1f}s)")

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parents[1] / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {len(rows)} rows -> {out_path}  (total: {time.time() - t_start:.1f}s)")
    print(f"Flagged at risk: {sum(1 for r in rows if r['at_risk'])}/{len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
