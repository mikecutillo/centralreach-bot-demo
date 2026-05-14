#!/usr/bin/env python3
"""
Seed sample data into a Salesforce Developer/Trial org.

Idempotent: re-running is safe. Each create is preceded by a SOQL lookup on
the natural key (Account.Name, Contact lastname+firstname, Opportunity.Name).
If found, skip; if not, create.

Run from project root after setting up .env:
    python demo/load_sample_data.py

Creates:
  - 6 Accounts (ABA / pediatric therapy orgs — credible CentralReach context)
  - 18 Contacts (3 per Account: Director of Operations, Clinical Director, CFO)
  - 7 Opportunities across stages (Negotiation, Proposal, Qualification, etc.)
  - ~7 Activities on Opps (designed so Acme ABA Clinic has a clear at-risk pattern:
    last touch was 23 days ago, Opp has been stuck in Negotiation for 45+ days).

The Acme ABA Clinic Opp "Acme Q3 Renewal Expansion" is the showcase target —
it's intentionally stale so the bot has a clear signal to flag.
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

# Add parent so we can import src/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from simple_salesforce import Salesforce

load_dotenv(override=True)


# Demo data — names contain "ABA" / "Care" / "Therapy" so they read as
# credible CentralReach customers.
ACCOUNTS = [
    {"Name": "Acme ABA Clinic", "Industry": "Healthcare", "AnnualRevenue": 4_500_000},
    {"Name": "Beacon Behavioral Health", "Industry": "Healthcare", "AnnualRevenue": 12_000_000},
    {"Name": "Cedar Hill Therapy Group", "Industry": "Healthcare", "AnnualRevenue": 2_800_000},
    {"Name": "Daybreak Autism Center", "Industry": "Healthcare", "AnnualRevenue": 8_400_000},
    {"Name": "Evergreen ABA Services", "Industry": "Healthcare", "AnnualRevenue": 6_200_000},
    {"Name": "Foothills Pediatric Therapy", "Industry": "Education", "AnnualRevenue": 3_100_000},
]

# Contacts — 3 per Account, varying titles
CONTACT_TEMPLATES = [
    {"FirstName": "Sarah", "LastName": "Chen", "Title": "Director of Operations"},
    {"FirstName": "Marcus", "LastName": "Davis", "Title": "Clinical Director"},
    {"FirstName": "Priya", "LastName": "Patel", "Title": "CFO"},
]

# Opportunities — names + stages designed so the LLM has clear at-risk patterns to find.
# The first two for "Acme ABA Clinic" are the showcase: one at-risk Negotiation, one healthy Proposal.
def build_opps(account_name: str, account_id: str) -> list[dict]:
    today = date.today()
    opps = []
    if "Acme" in account_name:
        # The headline at-risk Opp — used in the locked demo flow
        opps.append({
            "Name": "Acme Q3 Renewal Expansion",
            "AccountId": account_id,
            "StageName": "Negotiation",
            "Amount": 185_000,
            "CloseDate": (today + timedelta(days=21)).isoformat(),
            "Probability": 60,
        })
        opps.append({
            "Name": "Acme New Site License",
            "AccountId": account_id,
            "StageName": "Proposal",
            "Amount": 95_000,
            "CloseDate": (today + timedelta(days=42)).isoformat(),
            "Probability": 50,
        })
    elif "Beacon" in account_name:
        opps.append({
            "Name": "Beacon Platform Upgrade",
            "AccountId": account_id,
            "StageName": "Qualification",
            "Amount": 240_000,
            "CloseDate": (today + timedelta(days=60)).isoformat(),
            "Probability": 25,
        })
    elif "Cedar" in account_name:
        opps.append({
            "Name": "Cedar Hill Multi-site Rollout",
            "AccountId": account_id,
            "StageName": "Negotiation",
            "Amount": 120_000,
            "CloseDate": (today + timedelta(days=14)).isoformat(),
            "Probability": 70,
        })
    elif "Daybreak" in account_name:
        opps.append({
            "Name": "Daybreak Annual Renewal",
            "AccountId": account_id,
            "StageName": "Closed Won",
            "Amount": 175_000,
            "CloseDate": (today - timedelta(days=15)).isoformat(),
            "Probability": 100,
        })
        opps.append({
            "Name": "Daybreak Add-on: Reporting Module",
            "AccountId": account_id,
            "StageName": "Needs Analysis",
            "Amount": 35_000,
            "CloseDate": (today + timedelta(days=75)).isoformat(),
            "Probability": 20,
        })
    elif "Evergreen" in account_name:
        opps.append({
            "Name": "Evergreen Q4 Expansion",
            "AccountId": account_id,
            "StageName": "Proposal",
            "Amount": 88_000,
            "CloseDate": (today + timedelta(days=30)).isoformat(),
            "Probability": 45,
        })
    elif "Foothills" in account_name:
        opps.append({
            "Name": "Foothills Pilot",
            "AccountId": account_id,
            "StageName": "Discovery",
            "Amount": 24_000,
            "CloseDate": (today + timedelta(days=90)).isoformat(),
            "Probability": 15,
        })
    return opps


# Activities — designed so Acme's at-risk Opp has a clear sparse trail
def build_activities(account_name: str, opp_id: str | None, account_id: str) -> list[dict]:
    today = date.today()
    base = []
    if "Acme" in account_name and opp_id:
        # Sparse contact history — last touch 23 days ago. This is the LLM signal.
        base = [
            {"Subject": "Initial discovery call", "ActivityDate": (today - timedelta(days=67)).isoformat(),
             "Description": "Mapped current process, identified renewal date."},
            {"Subject": "Sent commercial proposal", "ActivityDate": (today - timedelta(days=45)).isoformat(),
             "Description": "Pricing options A/B/C delivered."},
            {"Subject": "Follow-up email — pricing questions", "ActivityDate": (today - timedelta(days=23)).isoformat(),
             "Description": "Sarah raised budget freeze concern, needs to confirm Q3 approval with CFO."},
        ]
    elif "Beacon" in account_name and opp_id:
        base = [
            {"Subject": "Demo with clinical team", "ActivityDate": (today - timedelta(days=12)).isoformat(),
             "Description": "Positive reception. Asked about FHIR export."},
            {"Subject": "Sent FHIR export spec doc", "ActivityDate": (today - timedelta(days=5)).isoformat(),
             "Description": "Awaiting feedback from IT."},
        ]
    elif "Cedar" in account_name and opp_id:
        base = [
            {"Subject": "Multi-site walkthrough", "ActivityDate": (today - timedelta(days=8)).isoformat(),
             "Description": "Final negotiations on volume pricing."},
            {"Subject": "Contract redline review", "ActivityDate": (today - timedelta(days=2)).isoformat(),
             "Description": "Legal sign-off expected Friday."},
        ]
    return [{**a, "WhatId": opp_id, "Status": "Completed", "Priority": "Normal"} for a in base if opp_id]


# ── Main ──────────────────────────────────────────────────────────────────


def _get_sf() -> Salesforce:
    # Use the same OAuth helper as the bot itself, for parity.
    from src.sfdc_client import get_oauth_session
    return get_oauth_session()


def _find_or_create_account(sf: Salesforce, payload: dict) -> tuple[str, bool]:
    """Returns (id, created_flag). Idempotent on Name."""
    existing = sf.query(f"SELECT Id FROM Account WHERE Name = '{payload['Name']}' LIMIT 1")["records"]
    if existing:
        return existing[0]["Id"], False
    result = sf.Account.create(payload)
    return result["id"], True


def _find_or_create_contact(sf: Salesforce, account_id: str, payload: dict) -> tuple[str, bool]:
    """Idempotent on (AccountId, LastName, FirstName)."""
    soql = (
        f"SELECT Id FROM Contact WHERE AccountId='{account_id}' "
        f"AND LastName='{payload['LastName']}' AND FirstName='{payload['FirstName']}' LIMIT 1"
    )
    existing = sf.query(soql)["records"]
    if existing:
        return existing[0]["Id"], False
    result = sf.Contact.create({**payload, "AccountId": account_id})
    return result["id"], True


def _find_or_create_opp(sf: Salesforce, payload: dict) -> tuple[str, bool]:
    """Idempotent on (AccountId, Name)."""
    existing = sf.query(
        f"SELECT Id FROM Opportunity WHERE AccountId='{payload['AccountId']}' "
        f"AND Name='{payload['Name']}' LIMIT 1"
    )["records"]
    if existing:
        return existing[0]["Id"], False
    result = sf.Opportunity.create(payload)
    return result["id"], True


def _create_activity_if_missing(sf: Salesforce, payload: dict) -> bool:
    """Idempotent on (WhatId, Subject, ActivityDate)."""
    existing = sf.query(
        f"SELECT Id FROM Task WHERE WhatId='{payload['WhatId']}' "
        f"AND Subject='{payload['Subject']}' AND ActivityDate={payload['ActivityDate']} LIMIT 1"
    )["records"]
    if existing:
        return False
    sf.Task.create(payload)
    return True


def main() -> None:
    sf = _get_sf()
    counts = {"accounts": [0, 0], "contacts": [0, 0], "opps": [0, 0], "activities": [0, 0]}

    for acc_payload in ACCOUNTS:
        acc_id, created = _find_or_create_account(sf, acc_payload)
        counts["accounts"][0 if created else 1] += 1
        print(f"  {'+' if created else '='} Account: {acc_payload['Name']} ({acc_id})")

        # Contacts
        for c in CONTACT_TEMPLATES:
            _, c_created = _find_or_create_contact(sf, acc_id, c)
            counts["contacts"][0 if c_created else 1] += 1

        # Opps
        for opp_payload in build_opps(acc_payload["Name"], acc_id):
            opp_id, o_created = _find_or_create_opp(sf, opp_payload)
            counts["opps"][0 if o_created else 1] += 1

            # Activities for this Opp
            for act_payload in build_activities(acc_payload["Name"], opp_id, acc_id):
                a_created = _create_activity_if_missing(sf, act_payload)
                counts["activities"][0 if a_created else 1] += 1

    print("\n── Summary ──")
    for label, (created, skipped) in counts.items():
        print(f"  {label}: {created} created, {skipped} already present (skipped)")
    if all(skipped > 0 and created == 0 for created, skipped in counts.values()):
        print("\n  [idempotent re-run — no changes]")


if __name__ == "__main__":
    main()
