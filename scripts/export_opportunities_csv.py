"""
Run OpportunityAgent over the expanded account set and write a flat CSV of
discovered cross-silo EXPANSION opportunities for the BI view.

One row per surfaced OpportunitySignal. Accounts with no genuine cross-silo
opportunity produce zero rows — that precision (no invented upsells) is the
whole point of the demo.

Usage:
    python scripts/export_opportunities_csv.py                   # data/opportunity-results.csv
    python scripts/export_opportunities_csv.py --limit 5         # smoke test
    python scripts/export_opportunities_csv.py --output some.csv

Cost: ~$1.50-2.50 in Anthropic calls (~90 graphs x Sonnet 4.6).
Time: ~8-15 min sequential.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

from src.llm_agent import OpportunityAgent  # noqa: E402
from scripts.expand_fixtures import build_expanded_set  # noqa: E402


CSV_FIELDS = [
    "account_id", "account_name", "account_industry", "account_arr",
    "opportunity_type", "recommended_action", "estimated_value", "confidence",
    "num_signals", "sources", "signals_fused_json", "why_missed",
    "primary_reason", "num_reasons",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default="data/opportunity-results.csv")
    ap.add_argument("--limit", type=int, default=0, help="0 = no limit")
    args = ap.parse_args()

    expanded = build_expanded_set()
    if args.limit > 0:
        expanded = expanded[: args.limit]

    agent = OpportunityAgent()
    rows: list[dict] = []

    print(f"Discovering cross-silo opportunities across {len(expanded)} accounts "
          f"(Sonnet 4.6; ~5-10s each)…")
    t_start = time.time()
    for i, (label, g) in enumerate(expanded, start=1):
        t0 = time.time()
        try:
            decision = agent.discover(g)
        except Exception as e:
            print(f"  [{i:>2}/{len(expanded)}]  FAILED  {label}: {e}")
            continue
        for o in decision.opportunities:
            rows.append({
                "account_id": g.account.id,
                "account_name": g.account.name,
                "account_industry": g.account.industry or "Unknown",
                "account_arr": int(g.account.arr or 0),
                "opportunity_type": o.opportunity_type,
                "recommended_action": o.recommended_action,
                "estimated_value": int(o.estimated_value or 0),
                "confidence": round(o.confidence, 2),
                "num_signals": len(o.signals_fused),
                "sources": "|".join(o.sources),
                "signals_fused_json": json.dumps(o.signals_fused, default=str),
                "why_missed": o.why_missed,
                "primary_reason": o.reasons[0] if o.reasons else "",
                "num_reasons": len(o.reasons),
            })
        print(f"  [{i:>2}/{len(expanded)}]  {label:<40}  opps={len(decision.opportunities)}  "
              f"({time.time() - t0:.1f}s)")

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parents[1] / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {len(rows)} opportunity rows -> {out_path}  "
          f"(total: {time.time() - t_start:.1f}s)")
    n_accounts = len({r["account_id"] for r in rows})
    print(f"Opportunities surfaced on {n_accounts} accounts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
