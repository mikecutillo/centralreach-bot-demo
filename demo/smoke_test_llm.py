#!/usr/bin/env python3
"""
Smoke test for the LLM agent — does NOT need Salesforce.

Constructs a hand-rolled AccountGraph in Python (no SFDC needed), calls Claude
with the same prompt the real bot uses, and prints the structured output.

Run with:
    cd ~/Documents/centralreach-bot-demo
    source .venv/bin/activate
    python demo/smoke_test_llm.py

What you'll see:
  1. The ontology tree printed (what Claude is going to see)
  2. The prompt itself (so you can read it)
  3. Claude's structured JSON response
  4. The bot's risk scores + proposed writes

Use this to learn what the bot does without needing the full SFDC setup.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

# Add project root so we can import src/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel

from src.llm_agent import TriageAgent
from src.ontology import Account, AccountGraph, Activity, Contact, Opportunity
from src.prompts import build_triage_prompt

load_dotenv(override=True)  # override=True so .env wins over any blank shell exports

console = Console()


def build_demo_graph() -> AccountGraph:
    """
    Construct a hand-rolled AccountGraph that mirrors what we'd get from
    Salesforce for "Acme ABA Clinic" — the showcase target with a clear
    at-risk pattern (sparse activity, stuck in Negotiation).
    """
    today = date.today()

    account = Account(
        id="001ACME000000001",
        name="Acme ABA Clinic",
        industry="Healthcare",
        arr=4_500_000,
        health_score=62,
        owner_id="005USER000000001",
    )

    contacts = [
        Contact(
            id="003CONTACT00001",
            name="Sarah Chen",
            title="Director of Operations",
            email="sarah@acme-aba.example",
            last_touched=today - timedelta(days=23),
        ),
        Contact(
            id="003CONTACT00002",
            name="Marcus Davis",
            title="Clinical Director",
            email="marcus@acme-aba.example",
            last_touched=today - timedelta(days=45),
        ),
        Contact(
            id="003CONTACT00003",
            name="Priya Patel",
            title="CFO",
            email="priya@acme-aba.example",
            last_touched=today - timedelta(days=60),
        ),
    ]

    opportunities = [
        Opportunity(
            id="006OPP0000000001",
            name="Acme Q3 Renewal Expansion",
            account_id=account.id,
            stage="Negotiation",
            amount=185_000,
            close_date=today + timedelta(days=21),
            days_in_stage=47,
            probability=60,
        ),
        Opportunity(
            id="006OPP0000000002",
            name="Acme New Site License",
            account_id=account.id,
            stage="Proposal",
            amount=95_000,
            close_date=today + timedelta(days=42),
            days_in_stage=14,
            probability=50,
        ),
    ]

    activities = [
        Activity(
            id="00TACT0000000001",
            type="Call",
            subject="Initial discovery call",
            activity_date=today - timedelta(days=67),
            description="Mapped current process. Identified renewal date and key decision criteria.",
            related_to_opp_id="006OPP0000000001",
        ),
        Activity(
            id="00TACT0000000002",
            type="Email",
            subject="Sent commercial proposal",
            activity_date=today - timedelta(days=45),
            description="Pricing options A/B/C delivered to Sarah. Awaiting CFO review.",
            related_to_opp_id="006OPP0000000001",
        ),
        Activity(
            id="00TACT0000000003",
            type="Email",
            subject="Follow-up email — pricing questions",
            activity_date=today - timedelta(days=23),
            description=(
                "Sarah raised budget freeze concern. Needs to confirm Q3 approval with CFO. "
                "No response since."
            ),
            related_to_opp_id="006OPP0000000001",
        ),
    ]

    return AccountGraph(
        account=account,
        contacts=contacts,
        opportunities=opportunities,
        activities=activities,
    )


def main() -> None:
    graph = build_demo_graph()

    # Step 1: print the ontology tree (what Claude will see)
    console.print(Panel(graph.tree_summary(), title="Step 1: Ontology pull (mocked)", border_style="cyan"))

    # Step 2: print the actual prompt
    prompt = build_triage_prompt(graph)
    console.print(Panel(prompt, title="Step 2: The user prompt sent to Claude", border_style="dim"))

    # Step 3: call Claude
    console.print("\n[bold]Step 3:[/bold] Calling Claude...\n")
    agent = TriageAgent()
    decision = agent.triage(graph)

    # Step 4: print the structured result
    console.print(f"\n[bold]Step 4:[/bold] Bot decision:\n")
    if not decision.risk_scores:
        console.print("[dim]No risk scores returned.[/dim]")
    for rs in decision.risk_scores:
        color = {"low": "green", "moderate": "yellow", "high": "red", "critical": "red bold"}[rs.risk_level]
        header = f"[{color}]{rs.risk_level.upper()}[/{color}] {rs.opportunity_id} | confidence {rs.confidence*100:.0f}% | at_risk={rs.at_risk}"
        body = "\n".join(f"  • {r}" for r in rs.reasons)
        body += f"\n\n  [bold]Suggested:[/bold] {rs.suggested_next_step}"
        if rs.indicators:
            body += "\n  [bold]Indicators cited:[/bold] " + ", ".join(f"{k}={v}" for k, v in rs.indicators.items())
        console.print(Panel(body, title=header, border_style=color))

    if decision.proposed_writes:
        console.print(f"\n[bold]Proposed Salesforce writes:[/bold]")
        for i, w in enumerate(decision.proposed_writes, 1):
            fields_str = ", ".join(f"{k}={v}" for k, v in w.fields.items())
            console.print(f"  [{i}] [cyan]{w.action}[/cyan] on [dim]{w.target_id}[/dim]")
            console.print(f"      fields: {fields_str}")
            console.print(f"      why: {w.rationale}\n")
    else:
        console.print("\n[dim]No writes proposed.[/dim]")

    console.print("\n[bold green]Smoke test complete.[/bold green]")
    console.print(
        "[dim]This proves the LLM + ontology + prompt layers all work without needing Salesforce. "
        "When you finish the SFDC auth setup, the full bot will read live Account graphs instead of this hardcoded one.[/dim]"
    )


if __name__ == "__main__":
    main()
