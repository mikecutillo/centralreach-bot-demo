"""
Salesforce client — typed wrapper around the simple-salesforce library.

What this module does:
  Read methods:
    - list_accounts(): browse Accounts in the org (useful for picking a demo target)
    - read_account_graph(name): pull one Account + its Contacts, Opps, Activities
      into the typed AccountGraph defined in ontology.py.

  Write methods:
    - write_activity(opp_id, ...): create a follow-up Task on an Opportunity
    - update_opportunity(opp_id, fields): patch an Opp's fields

Auth: username + password + security token (simple-salesforce default flow).
This is the fastest auth for development. Production would use a Connected App
with JWT bearer flow — more secure, no password in env.

How Salesforce IDs work (for future reference):
  - Account IDs start with "001"
  - Contact IDs start with "003"
  - Opportunity IDs start with "006"
  - Task IDs start with "00T"
  - The WhatId field on a Task points to either an Account or Opportunity
    (we use that to attach our follow-up tasks to the Opp directly).
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta

import requests
from dotenv import load_dotenv
from simple_salesforce import Salesforce

from .ontology import Account, AccountGraph, Activity, Contact, Opportunity

load_dotenv(override=True)  # override=True so .env wins over any blank shell exports


def get_oauth_session() -> Salesforce:
    """
    Get an authenticated Salesforce client using OAuth 2.0 Client Credentials Flow.

    Requires .env:
      SFDC_DOMAIN          (your My Domain URL host, e.g. "yourorg-dev-ed.develop.my.salesforce.com")
      SFDC_CLIENT_ID       (Connected App Consumer Key)
      SFDC_CLIENT_SECRET   (Connected App Consumer Secret)
    """
    domain = os.environ["SFDC_DOMAIN"].rstrip("/").replace("https://", "")
    token_url = f"https://{domain}/services/oauth2/token"
    resp = requests.post(
        token_url,
        data={
            "grant_type": "client_credentials",
            "client_id": os.environ["SFDC_CLIENT_ID"],
            "client_secret": os.environ["SFDC_CLIENT_SECRET"],
        },
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"OAuth token request failed ({resp.status_code}): {resp.text}")
    data = resp.json()
    return Salesforce(session_id=data["access_token"], instance_url=data["instance_url"])


class SFDCClient:
    """Thin wrapper over simple-salesforce with typed read/write methods."""

    def __init__(self) -> None:
        self.sf = get_oauth_session()

    # ── Read path ──────────────────────────────────────────────────────────

    def list_accounts(self, limit: int = 20) -> list[Account]:
        """Browse available accounts in the org (for demo discovery)."""
        soql = (
            "SELECT Id, Name, Industry, AnnualRevenue, OwnerId "
            "FROM Account ORDER BY Name LIMIT {limit}"
        ).format(limit=limit)
        rows = self.sf.query_all(soql)["records"]
        return [
            Account(
                id=r["Id"],
                name=r["Name"],
                industry=r.get("Industry"),
                arr=r.get("AnnualRevenue"),
                owner_id=r.get("OwnerId"),
            )
            for r in rows
        ]

    def read_account_graph(self, account_name: str) -> AccountGraph:
        """
        Walk an Account into a full entity graph — Contacts, Opps, recent Activities.

        This is the prompt's input — the ontology realized.
        """
        # Account root
        acc_rows = self.sf.query(
            f"SELECT Id, Name, Industry, AnnualRevenue, OwnerId "
            f"FROM Account WHERE Name = '{_escape(account_name)}' LIMIT 1"
        )["records"]
        if not acc_rows:
            raise ValueError(f"No Account named '{account_name}' found")
        a = acc_rows[0]
        account = Account(
            id=a["Id"],
            name=a["Name"],
            industry=a.get("Industry"),
            arr=a.get("AnnualRevenue"),
            owner_id=a.get("OwnerId"),
        )

        # Contacts
        c_rows = self.sf.query(
            f"SELECT Id, Name, Title, Email, LastActivityDate "
            f"FROM Contact WHERE AccountId = '{account.id}' ORDER BY LastActivityDate DESC NULLS LAST LIMIT 10"
        )["records"]
        contacts = [
            Contact(
                id=c["Id"],
                name=c["Name"],
                title=c.get("Title"),
                email=c.get("Email"),
                last_touched=_parse_date(c.get("LastActivityDate")),
            )
            for c in c_rows
        ]

        # Opportunities
        o_rows = self.sf.query(
            f"SELECT Id, Name, StageName, Amount, CloseDate, Probability "
            f"FROM Opportunity WHERE AccountId = '{account.id}' ORDER BY CloseDate DESC LIMIT 20"
        )["records"]
        opportunities = []
        for o in o_rows:
            close = _parse_date(o.get("CloseDate")) or date.today()
            opportunities.append(
                Opportunity(
                    id=o["Id"],
                    name=o["Name"],
                    account_id=account.id,
                    stage=o["StageName"],
                    amount=float(o.get("Amount") or 0),
                    close_date=close,
                    days_in_stage=_days_since(o.get("LastStageChangeDate")),
                    probability=int(o.get("Probability") or 0),
                )
            )

        # Activities (Tasks + Events, last 90 days)
        cutoff = (date.today() - timedelta(days=90)).isoformat()
        t_rows = self.sf.query(
            f"SELECT Id, Subject, ActivityDate, Description, WhatId "
            f"FROM Task WHERE AccountId = '{account.id}' AND ActivityDate >= {cutoff} "
            f"ORDER BY ActivityDate DESC LIMIT 30"
        )["records"]
        activities = [
            Activity(
                id=t["Id"],
                type="Task",
                subject=t.get("Subject") or "(no subject)",
                activity_date=_parse_date(t.get("ActivityDate")) or date.today(),
                description=t.get("Description"),
                related_to_opp_id=t.get("WhatId") if t.get("WhatId", "").startswith("006") else None,
            )
            for t in t_rows
        ]

        return AccountGraph(
            account=account,
            contacts=contacts,
            opportunities=opportunities,
            activities=activities,
        )

    # ── Write path ──────────────────────────────────────────────────────────

    def write_activity(
        self,
        opp_id: str,
        subject: str,
        description: str,
        owner_id: str | None = None,
    ) -> str:
        """Create a follow-up Task on an Opportunity. Returns new Task ID."""
        payload = {
            "Subject": subject,
            "Description": description,
            "WhatId": opp_id,
            "ActivityDate": date.today().isoformat(),
            "Status": "Not Started",
            "Priority": "High",
        }
        if owner_id:
            payload["OwnerId"] = owner_id
        result = self.sf.Task.create(payload)
        return result["id"]

    def update_opportunity(self, opp_id: str, fields: dict) -> None:
        """Patch fields on an Opportunity record."""
        self.sf.Opportunity.update(opp_id, fields)


# ── Helpers ────────────────────────────────────────────────────────────────


def _escape(s: str) -> str:
    """SOQL string escape — single quotes only matter."""
    return s.replace("'", "\\'")


def _parse_date(value) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _days_since(iso_dt) -> int:
    """Days since a Salesforce datetime string. 0 if missing."""
    if not iso_dt:
        return 0
    try:
        dt = datetime.strptime(iso_dt[:10], "%Y-%m-%d").date()
        return (date.today() - dt).days
    except (ValueError, TypeError):
        return 0
