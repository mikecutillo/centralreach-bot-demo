#!/usr/bin/env python3
"""
Seed the expanded ~90-account dataset into a Salesforce Developer/Trial org.

Consumes the SAME deterministic generator the dashboards use
(scripts.expand_fixtures.build_expanded_set) so the live org and the BI views
tell one coherent story.

Idempotent: re-running is safe. Every create is preceded by a SOQL lookup on
the natural key (Account.Name, Contact lastname+firstname, Opportunity.Name,
Task whatid+subject+date). Found ⇒ skip; missing ⇒ create.

Resilient: a single bad record (e.g. a stage value the org's picklist rejects)
is caught, counted, and the load continues. Best-effort by design — the
reviewable artifact is the dashboards; the live org is for the LWC/CLI demo.

Multi-source provenance: each Activity carries a `source` silo (Salesforce /
Gong / Email / Support / Product). Salesforce Task has no standard source
field, so the silo is preserved in the Subject (already tagged, e.g. "[Gong]")
and prepended to the Description.

Run from project root after setting up .env:
    python demo/load_sample_data.py                 # load all ~90
    python demo/load_sample_data.py --limit 20      # first 20 (faster smoke)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from simple_salesforce import Salesforce

load_dotenv(override=True)

from scripts.expand_fixtures import build_expanded_set  # noqa: E402
from src.ontology import AccountGraph  # noqa: E402


# ── Idempotent helpers (resilient: never abort the whole run) ──────────────


def _get_sf() -> Salesforce:
    from src.sfdc_client import get_oauth_session
    return get_oauth_session()


def _soql_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _find_or_create_account(sf: Salesforce, payload: dict) -> tuple[str | None, bool]:
    try:
        name = _soql_escape(payload["Name"])
        existing = sf.query(f"SELECT Id FROM Account WHERE Name = '{name}' LIMIT 1")["records"]
        if existing:
            return existing[0]["Id"], False
        return sf.Account.create(payload)["id"], True
    except Exception as e:
        print(f"    ! account '{payload.get('Name')}' failed: {str(e)[:120]}")
        return None, False


def _find_or_create_contact(sf: Salesforce, account_id: str, payload: dict) -> bool:
    try:
        ln, fn = _soql_escape(payload["LastName"]), _soql_escape(payload["FirstName"])
        existing = sf.query(
            f"SELECT Id FROM Contact WHERE AccountId='{account_id}' "
            f"AND LastName='{ln}' AND FirstName='{fn}' LIMIT 1"
        )["records"]
        if existing:
            return False
        sf.Contact.create({**payload, "AccountId": account_id})
        return True
    except Exception as e:
        print(f"    ! contact '{payload.get('FirstName')} {payload.get('LastName')}' failed: {str(e)[:100]}")
        return False


def _find_or_create_opp(sf: Salesforce, payload: dict) -> tuple[str | None, bool]:
    try:
        nm = _soql_escape(payload["Name"])
        existing = sf.query(
            f"SELECT Id FROM Opportunity WHERE AccountId='{payload['AccountId']}' "
            f"AND Name='{nm}' LIMIT 1"
        )["records"]
        if existing:
            return existing[0]["Id"], False
        return sf.Opportunity.create(payload)["id"], True
    except Exception as e:
        print(f"    ! opp '{payload.get('Name')}' failed: {str(e)[:120]}")
        return None, False


def _create_activity_if_missing(sf: Salesforce, payload: dict) -> bool:
    try:
        subj = _soql_escape(payload["Subject"])
        existing = sf.query(
            f"SELECT Id FROM Task WHERE WhatId='{payload['WhatId']}' "
            f"AND Subject='{subj}' AND ActivityDate={payload['ActivityDate']} LIMIT 1"
        )["records"]
        if existing:
            return False
        sf.Task.create(payload)
        return True
    except Exception as e:
        print(f"    ! task '{payload.get('Subject')}' failed: {str(e)[:100]}")
        return False


def _split_name(full: str) -> tuple[str, str]:
    parts = full.strip().split()
    if len(parts) == 1:
        return ("", parts[0])
    return (" ".join(parts[:-1]), parts[-1])


# ── Main ───────────────────────────────────────────────────────────────────


def _load_graph(sf: Salesforce, graph: AccountGraph, counts: dict) -> None:
    acc_id, created = _find_or_create_account(sf, {
        "Name": graph.account.name,
        "Industry": graph.account.industry or "Healthcare",
        "AnnualRevenue": int(graph.account.arr or 0),
    })
    if acc_id is None:
        counts["accounts"][2] += 1
        return
    counts["accounts"][0 if created else 1] += 1
    print(f"  {'+' if created else '='} {graph.account.name} ({acc_id})")

    for c in graph.contacts:
        first, last = _split_name(c.name)
        if _find_or_create_contact(sf, acc_id, {
            "FirstName": first, "LastName": last,
            "Title": c.title or "", "Email": c.email or None,
        }):
            counts["contacts"][0] += 1
        else:
            counts["contacts"][1] += 1

    opp_id_by_syn: dict[str, str] = {}
    for o in graph.opportunities:
        opp_id, o_created = _find_or_create_opp(sf, {
            "Name": o.name, "AccountId": acc_id,
            "StageName": o.stage, "Amount": float(o.amount),
            "CloseDate": o.close_date.isoformat(),
            "Probability": int(o.probability),
        })
        if opp_id is None:
            counts["opps"][2] += 1
            continue
        counts["opps"][0 if o_created else 1] += 1
        opp_id_by_syn[o.id] = opp_id

    for a in graph.activities:
        what_id = opp_id_by_syn.get(a.related_to_opp_id or "", acc_id)
        desc = a.description or ""
        if a.source and a.source != "Salesforce" and not a.subject.startswith("["):
            desc = f"[source: {a.source}] {desc}"
        elif a.source:
            desc = f"[source: {a.source}] {desc}"
        if _create_activity_if_missing(sf, {
            "Subject": a.subject, "ActivityDate": a.activity_date.isoformat(),
            "Description": desc[:32000], "WhatId": what_id,
            "Status": "Completed", "Priority": "Normal",
        }):
            counts["activities"][0] += 1
        else:
            counts["activities"][1] += 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="0 = all ~90 accounts")
    args = ap.parse_args()

    expanded = build_expanded_set()
    if args.limit > 0:
        expanded = expanded[: args.limit]

    sf = _get_sf()
    # [created, skipped, failed]
    counts = {"accounts": [0, 0, 0], "contacts": [0, 0, 0],
              "opps": [0, 0, 0], "activities": [0, 0, 0]}

    print(f"Loading {len(expanded)} accounts into Salesforce (idempotent)…")
    for i, (label, graph) in enumerate(expanded, start=1):
        print(f"[{i:>2}/{len(expanded)}] {label}")
        _load_graph(sf, graph, counts)

    print("\n── Summary ──")
    for k, (created, skipped, failed) in counts.items():
        print(f"  {k}: {created} created, {skipped} skipped, {failed} failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
