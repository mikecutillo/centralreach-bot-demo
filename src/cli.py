"""
CLI entrypoint for the triage bot.

Usage:
    python -m src.cli list-accounts
    python -m src.cli triage --account "Acme ABA Clinic"
    python -m src.cli triage --account "Acme ABA Clinic" --dry-run  # don't write
    python -m src.cli triage --account "Acme ABA Clinic" --auto     # skip confirmation

The flow:
  1. Read AccountGraph from Salesforce (Account + Contacts + Opps + Activities)
  2. Print the ontology tree so you can see what the LLM is seeing
  3. Call LLM, get TriageDecision (risk scores + proposed writes)
  4. Print risk scores with reasons + confidence per Opportunity
  5. For each proposed write, ask the human y/n (unless --auto)
  6. Execute confirmed writes via Salesforce REST API, print new record IDs

Why the human confirmation step matters: any AI touching CRM data should
default to "propose + ask" rather than "act autonomously." A bot creating
Tasks or modifying Opportunities without a human pass is a churn risk.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .llm_agent import TriageAgent
from .ontology import ProposedWrite, RiskScore, TriageDecision
from .sfdc_client import SFDCClient

load_dotenv(override=True)

app = typer.Typer(help="Salesforce triage bot — LLM <-> CRM automation demo for CentralReach.")
console = Console()


@app.command("list-accounts")
def list_accounts(limit: int = typer.Option(20, help="Max accounts to show")):
    """List Accounts in the connected SFDC org — useful for picking a demo target."""
    sf = SFDCClient()
    accts = sf.list_accounts(limit=limit)
    table = Table(title=f"Accounts (first {len(accts)})")
    table.add_column("Id", style="dim")
    table.add_column("Name")
    table.add_column("Industry", style="cyan")
    table.add_column("ARR", style="green")
    for a in accts:
        arr = f"${a.arr:,.0f}" if a.arr else "—"
        table.add_row(a.id, a.name, a.industry or "—", arr)
    console.print(table)


@app.command("triage")
def triage(
    account: str = typer.Option(..., "--account", "-a", help="Account Name to triage"),
    auto: bool = typer.Option(False, "--auto", help="Skip human confirmation (live writes)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show decision, never write to SFDC"),
    mode: str = typer.Option("zero-shot", "--mode", "-m", help="Prompt mode: zero-shot or few-shot"),
):
    """Triage an Account: read graph, score risk, propose + (with confirmation) execute writes."""

    sf = SFDCClient()

    # 1. Read graph
    console.print(f"\n[bold]Step 1/4[/bold] Reading Account graph from Salesforce...\n")
    graph = sf.read_account_graph(account)
    console.print(Panel(graph.tree_summary(), title="Ontology pull", border_style="cyan"))

    # 2. LLM triage
    if mode not in ("zero-shot", "few-shot"):
        console.print(f"[red]Invalid --mode {mode}; must be 'zero-shot' or 'few-shot'.[/red]")
        raise typer.Exit(1)
    console.print(f"\n[bold]Step 2/4[/bold] Calling Claude with ontology-shaped prompt ([cyan]mode={mode}[/cyan])...\n")
    agent = TriageAgent(mode=mode)
    decision = agent.triage(graph)

    # 3. Print risk scores
    console.print(f"\n[bold]Step 3/4[/bold] Risk assessment:\n")
    _print_risk_scores(decision)

    if dry_run:
        console.print("\n[yellow]--dry-run set, skipping writes.[/yellow]")
        _print_proposed_writes(decision)
        return

    # 4. Confirm + execute writes
    if not decision.proposed_writes:
        console.print("\n[dim]No writes proposed.[/dim]")
        return

    console.print(f"\n[bold]Step 4/4[/bold] Proposed Salesforce writes:\n")
    _print_proposed_writes(decision)

    executed_ids: list[str] = []
    for w in decision.proposed_writes:
        if not auto:
            confirm = typer.confirm(f"  -> Execute? ({w.action} on {w.target_id})", default=False)
            if not confirm:
                console.print(f"     [yellow]skipped[/yellow]")
                continue
        try:
            new_id = _execute_write(sf, w)
            executed_ids.append(new_id)
            console.print(f"     [green]written -> {new_id}[/green]")
        except Exception as e:
            console.print(f"     [red]error: {e}[/red]")

    console.print(f"\n[bold green]Done.[/bold green] {len(executed_ids)} write(s) committed.")


def _print_risk_scores(decision: TriageDecision) -> None:
    if not decision.risk_scores:
        console.print("[dim]No risk scores returned.[/dim]")
        return
    for rs in decision.risk_scores:
        color = {"low": "green", "moderate": "yellow", "high": "red", "critical": "red bold"}[rs.risk_level]
        rev = f" • [bold]revenue at risk: ${rs.revenue_at_risk:,.0f}[/bold]" if rs.revenue_at_risk else ""
        header = f"[{color}]{rs.risk_level.upper()}[/{color}] {rs.opportunity_id} — confidence {rs.confidence*100:.0f}%{rev}"
        body_lines = [f"  • {r}" for r in rs.reasons]
        body_lines.append(f"\n  [bold]Suggested:[/bold] {rs.suggested_next_step}")
        console.print(Panel("\n".join(body_lines), title=header, border_style=color))


def _print_proposed_writes(decision: TriageDecision) -> None:
    for i, w in enumerate(decision.proposed_writes, 1):
        fields_str = ", ".join(f"{k}={v}" for k, v in w.fields.items())
        console.print(f"  [{i}] [cyan]{w.action}[/cyan] on [dim]{w.target_id}[/dim]")
        console.print(f"      fields: {fields_str}")
        console.print(f"      why: {w.rationale}\n")


def _execute_write(sf: SFDCClient, write: ProposedWrite) -> str:
    """Dispatch the proposed write to the right SFDC method."""
    if write.action == "create_activity":
        subject = write.fields.get("Subject") or write.rationale[:80]
        description = write.fields.get("Description") or write.rationale
        return sf.write_activity(write.target_id, subject, description)
    elif write.action == "update_opportunity":
        sf.update_opportunity(write.target_id, write.fields)
        return write.target_id
    raise ValueError(f"Unknown action: {write.action}")


if __name__ == "__main__":
    app()
