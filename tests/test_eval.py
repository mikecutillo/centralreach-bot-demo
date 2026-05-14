#!/usr/bin/env python3
"""
Eval test runner.

Runs each case in test_cases.yaml against the real LLM via TriageAgent,
applies the 3 RAGAS-shaped metrics, prints a scorecard.

Run:
    cd ~/Documents/centralreach-bot-demo
    source .venv/bin/activate
    pytest tests/test_eval.py -v -s
    # OR directly:
    python tests/test_eval.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

# Add project root so we can import src/ and tests/fixtures
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.eval import (
    CaseResult,
    Scorecard,
    answer_relevance,
    context_precision,
    faithfulness,
)
from src.llm_agent import TriageAgent
from tests.fixtures import ALL_FIXTURES

load_dotenv(override=True)

console = Console()


def run_eval() -> Scorecard:
    cases_path = Path(__file__).resolve().parent / "test_cases.yaml"
    with cases_path.open() as f:
        config = yaml.safe_load(f)

    agent = TriageAgent()
    case_results: list[CaseResult] = []

    for case in config["cases"]:
        console.print(f"\n[bold cyan]Running:[/bold cyan] {case['name']}")
        graph = ALL_FIXTURES[case["fixture"]]()
        try:
            decision = agent.triage(graph)
        except Exception as e:
            console.print(f"  [red]ERROR calling LLM:[/red] {e}")
            case_results.append(CaseResult(
                name=case["name"], faithfulness=0, answer_relevance=0,
                context_precision=0, passed=False, notes=[f"LLM error: {e}"]
            ))
            continue

        expected = case["expected"]
        f_score, f_issues = faithfulness(graph, decision)
        a_score, a_issues = answer_relevance(
            decision,
            expected_at_risk=set(expected["at_risk_opps"]),
            expected_healthy=set(expected["healthy_opps"]),
            expected_not_returned=set(expected["not_returned_opps"]),
        )
        c_score, c_issues = context_precision(
            decision,
            expected_cited_activities=dict(expected["cited_activity_ids"]),
            expected_reasons_must_mention=dict(expected["reasons_must_mention"]),
        )
        passed = f_score >= 0.7 and a_score >= 0.7 and c_score >= 0.5
        notes = f_issues + a_issues + c_issues

        case_results.append(CaseResult(
            name=case["name"],
            faithfulness=f_score,
            answer_relevance=a_score,
            context_precision=c_score,
            passed=passed,
            notes=notes,
        ))
        status = "[green]PASS[/green]" if passed else "[red]FAIL[/red]"
        console.print(f"  {status} faithfulness={f_score:.2f} relevance={a_score:.2f} precision={c_score:.2f}")
        for n in notes[:3]:
            console.print(f"    [dim]- {n}[/dim]")

    return Scorecard(cases=case_results)


def print_scorecard(card: Scorecard) -> None:
    console.print("\n" + "=" * 70)
    console.print("[bold]RAGAS-Shaped Scorecard[/bold]\n")
    table = Table(show_header=True, header_style="bold")
    table.add_column("Case", style="cyan", width=40)
    table.add_column("Faith.", justify="right")
    table.add_column("Rel.", justify="right")
    table.add_column("Prec.", justify="right")
    table.add_column("Status", justify="center")
    for c in card.cases:
        status = "[green]PASS[/green]" if c.passed else "[red]FAIL[/red]"
        table.add_row(c.name, f"{c.faithfulness:.2f}", f"{c.answer_relevance:.2f}", f"{c.context_precision:.2f}", status)
    table.add_row(
        "[bold]AVERAGE[/bold]",
        f"[bold]{card.faithfulness:.2f}[/bold]",
        f"[bold]{card.answer_relevance:.2f}[/bold]",
        f"[bold]{card.context_precision:.2f}[/bold]",
        f"[bold]{card.pass_rate}[/bold]",
    )
    console.print(table)
    console.print("\n[bold]Faithfulness[/bold]: LLM cited real values from the graph (no hallucination) (target ≥ 0.85)")
    console.print("[bold]Answer Relevance[/bold]: at_risk flags match expectations (target ≥ 0.85)")
    console.print("[bold]Context Precision[/bold]: LLM cited the right Activity IDs / keywords (target ≥ 0.65)")


def test_eval_passes_majority() -> None:
    """pytest entry: at minimum, majority of cases must pass."""
    card = run_eval()
    print_scorecard(card)
    passed = sum(c.passed for c in card.cases)
    assert passed >= len(card.cases) // 2 + 1, f"Only {passed}/{len(card.cases)} cases passed"


if __name__ == "__main__":
    card = run_eval()
    print_scorecard(card)
