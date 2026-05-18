"""
Read data/triage-results.csv and build:
  1. walking-deck-v2/triage-results.json   (the chatbot tool data source)
  2. walking-deck-v2/dashboard.html        (interactive Plotly dashboard)

The Plotly dashboard mirrors the planned Tableau workbook:
  - 3 KPI tiles: at-risk count, total revenue at risk, avg confidence
  - Bar: revenue at risk by industry
  - Heatmap: risk_level × stage
  - Table: top 10 at-risk opps with cited reasons

A single self-contained HTML file (Plotly CDN, no build step), deployable as
a static asset on Vercel alongside the walking deck.

Usage:
    python scripts/build_dashboard.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path


CSV_PATH = Path("data/triage-results.csv")
JSON_OUT = Path.home() / ".openclaw/workspace-shared/walking-deck-v2/api/triage-results.json"
HTML_OUT = Path.home() / ".openclaw/workspace-shared/walking-deck-v2/dashboard.html"


def _load_rows() -> list[dict]:
    path = Path(__file__).resolve().parents[1] / CSV_PATH
    with path.open() as f:
        rows = list(csv.DictReader(f))
    # Coerce numeric fields
    for r in rows:
        for k in ("account_arr", "account_health_score", "opp_amount", "opp_probability",
                  "opp_days_in_stage", "confidence", "revenue_at_risk", "num_reasons"):
            try:
                r[k] = float(r[k]) if "." in r.get(k, "") else int(r.get(k, 0) or 0)
            except (ValueError, TypeError):
                r[k] = 0
        r["at_risk"] = r.get("at_risk", "False").lower() == "true"
    return rows


def _dump_json(rows: list[dict]) -> None:
    JSON_OUT.parent.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(rows, indent=2, default=str))
    print(f"Wrote {len(rows)} rows -> {JSON_OUT}")


def _build_dashboard(rows: list[dict]) -> None:
    flagged = [r for r in rows if r["at_risk"]]
    n_at_risk = len(flagged)
    n_total_opps = len(rows)
    total_rar = sum(int(r["revenue_at_risk"]) for r in flagged)
    avg_conf = (
        sum(float(r["confidence"]) for r in flagged) / max(len(flagged), 1)
    )

    # Revenue at risk by industry
    rar_by_industry: dict[str, float] = {}
    for r in flagged:
        industry = r["account_industry"]
        rar_by_industry[industry] = rar_by_industry.get(industry, 0.0) + float(r["revenue_at_risk"])
    industries = sorted(rar_by_industry.keys())
    rar_values = [int(rar_by_industry[i]) for i in industries]

    # Risk level x Stage heatmap
    risk_levels = ["low", "moderate", "high", "critical"]
    stages = ["Prospecting", "Qualification", "Needs Analysis", "Proposal", "Negotiation"]
    heatmap_z = [[0] * len(stages) for _ in risk_levels]
    for r in flagged:
        rl = r["risk_level"].lower()
        if rl in risk_levels and r["opp_stage"] in stages:
            heatmap_z[risk_levels.index(rl)][stages.index(r["opp_stage"])] += 1

    # Top 10 at-risk
    top10 = sorted(flagged, key=lambda r: int(r["revenue_at_risk"]), reverse=True)[:10]

    # HTML scaffold using Plotly via CDN
    plotly_data_bar = {
        "type": "bar",
        "orientation": "h",
        "x": rar_values,
        "y": industries,
        "marker": {"color": "#C4451A"},
        "text": [f"${v:,}" for v in rar_values],
        "textposition": "outside",
        "hovertemplate": "<b>%{y}</b><br>Revenue at risk: $%{x:,}<extra></extra>",
    }
    plotly_data_heatmap = {
        "type": "heatmap",
        "z": heatmap_z,
        "x": stages,
        "y": risk_levels,
        "colorscale": [[0, "#F4EEE2"], [0.3, "#F2D7C8"], [0.7, "#C4451A"], [1.0, "#8E2C0A"]],
        "showscale": True,
        "hovertemplate": "Risk: <b>%{y}</b><br>Stage: <b>%{x}</b><br>Count: %{z}<extra></extra>",
    }

    top10_rows_html = "\n".join(
        f"""<tr>
            <td>{r['account_name']}</td>
            <td>{r['opp_name']}</td>
            <td><span class="risk-pill risk-{r['risk_level']}">{r['risk_level'].upper()}</span></td>
            <td style="text-align: right;">${int(r['revenue_at_risk']):,}</td>
            <td style="text-align: right;">{int(r['confidence'] * 100)}%</td>
            <td class="reason">{r['primary_reason'][:220]}{'…' if len(r['primary_reason']) > 220 else ''}</td>
        </tr>"""
        for r in top10
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Triage Dashboard · CentralReach AI Demo · Mike Cutillo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Live dashboard of LLM-driven at-risk opportunity triage. Built by Mike Cutillo for the CentralReach interview.">
<link rel="stylesheet" href="deck.css">
<style>
  body {{ margin: 0; background: var(--paper); color: var(--ink); font-family: var(--font-sans); }}
  .dash {{ max-width: 1240px; margin: 0 auto; padding: 24px 20px 60px; }}
  .dash-header {{ border-bottom: 1px solid var(--ink-5); padding-bottom: 16px; margin-bottom: 22px; }}
  .dash-header .kicker {{ font-family: var(--font-mono); font-size: 12px; letter-spacing: 0.16em; text-transform: uppercase; color: var(--accent); }}
  .dash-header h1 {{ font-family: var(--font-serif); font-size: clamp(28px, 4.5vw, 40px); margin: 6px 0; font-weight: 500; }}
  .dash-header p {{ max-width: 64ch; color: var(--ink-3); margin: 4px 0 0; line-height: 1.55; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 26px; }}
  .kpi {{ background: var(--paper-2); border: 1px solid var(--ink-5); padding: 18px; }}
  .kpi .label {{ font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ink-3); }}
  .kpi .value {{ font-family: var(--font-serif); font-size: 40px; line-height: 1.1; margin-top: 4px; color: var(--ink); }}
  .kpi .sub {{ font-size: 12px; color: var(--ink-4); margin-top: 4px; font-family: var(--font-mono); letter-spacing: 0.04em; }}
  .chart-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 26px; }}
  @media (max-width: 880px) {{ .chart-row {{ grid-template-columns: 1fr; }} }}
  .chart-card {{ background: var(--paper-2); border: 1px solid var(--ink-5); padding: 16px 16px 4px; }}
  .chart-card h3 {{ font-family: var(--font-mono); font-size: 12px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ink-3); margin: 0 0 8px; }}
  .table-card {{ background: var(--paper-2); border: 1px solid var(--ink-5); padding: 16px; }}
  .table-card h3 {{ font-family: var(--font-mono); font-size: 12px; letter-spacing: 0.14em; text-transform: uppercase; color: var(--ink-3); margin: 0 0 12px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--ink-5); font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--ink-3); }}
  td {{ padding: 10px; border-bottom: 1px solid var(--paper-edge); vertical-align: top; }}
  td.reason {{ color: var(--ink-3); font-size: 13px; line-height: 1.45; }}
  .risk-pill {{ display: inline-block; padding: 2px 8px; border-radius: 2px; font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.06em; }}
  .risk-low {{ background: #DCE9D6; color: #2C5023; }}
  .risk-moderate {{ background: #F2DDB8; color: #5A4214; }}
  .risk-high {{ background: var(--accent-tint); color: var(--accent-deep); }}
  .risk-critical {{ background: var(--accent); color: #fff; }}
  .nav-back {{ font-family: var(--font-mono); font-size: 12px; letter-spacing: 0.06em; color: var(--accent); text-decoration: none; }}
  .footer {{ font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.06em; color: var(--ink-4); margin-top: 32px; padding-top: 16px; border-top: 1px solid var(--ink-5); }}
  .footer a {{ color: var(--ink-2); }}
</style>
</head>
<body>
<main class="dash">
  <header class="dash-header">
    <div class="kicker">Triage Dashboard · LLM → CRM → BI</div>
    <h1>AI-surfaced pipeline risk across 30 ABA-clinic accounts</h1>
    <p>
      Each row generated by an LLM bot reading the Account ↔ Contact ↔ Opportunity ↔ Activity graph and reasoning about churn signals.
      Same engine drives the <a href="/" style="color: var(--accent);">walking deck</a>, the
      <a href="https://centralreach-bot-demo.vercel.app/api/triage" style="color: var(--accent);">HTTP API</a>,
      the <a href="https://github.com/mikecutillo/centralreach-bot-demo" style="color: var(--accent);">Salesforce LWC</a>,
      and the <a href="/chat" style="color: var(--accent);">conversational tool-use surface</a>.
    </p>
    <p style="margin-top: 10px;">
      <a class="nav-back" href="/">← back to walking deck</a> &nbsp;·&nbsp;
      <a class="nav-back" href="/chat">→ chat with the bot</a>
    </p>
  </header>

  <section class="kpi-row">
    <div class="kpi">
      <div class="label">At-risk Opps</div>
      <div class="value">{n_at_risk}</div>
      <div class="sub">of {n_total_opps} open opportunities</div>
    </div>
    <div class="kpi">
      <div class="label">Revenue at Risk</div>
      <div class="value">${total_rar:,}</div>
      <div class="sub">weighted by risk-level &amp; gap to close</div>
    </div>
    <div class="kpi">
      <div class="label">Avg Confidence</div>
      <div class="value">{int(avg_conf * 100)}%</div>
      <div class="sub">LLM self-reported, eval-validated</div>
    </div>
  </section>

  <section class="chart-row">
    <div class="chart-card">
      <h3>Revenue at Risk · by Industry</h3>
      <div id="chart-industry" style="width:100%; height:300px;"></div>
    </div>
    <div class="chart-card">
      <h3>Risk Level × Stage · Count</h3>
      <div id="chart-heatmap" style="width:100%; height:300px;"></div>
    </div>
  </section>

  <section class="table-card">
    <h3>Top 10 At-Risk Opportunities · with bot-cited reasons</h3>
    <table>
      <thead>
        <tr>
          <th>Account</th>
          <th>Opportunity</th>
          <th>Risk</th>
          <th style="text-align: right;">Revenue at Risk</th>
          <th style="text-align: right;">Confidence</th>
          <th>Primary Reason</th>
        </tr>
      </thead>
      <tbody>
{top10_rows_html}
      </tbody>
    </table>
  </section>

  <div class="footer">
    Built with <a href="https://plotly.com">Plotly</a>. Same data (<code>data/triage-results.csv</code>) also feeds the
    <a href="https://github.com/mikecutillo/centralreach-bot-demo/blob/main/tableau/CentralReach-Triage-Dashboard.twbx">Tableau workbook (.twbx)</a> in the repo — open in Tableau Desktop or the free Tableau Reader.
    Generated {n_total_opps} rows from 30 hand-crafted + synthetic ABA-clinic AccountGraphs.
  </div>
</main>

<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
<script>
  const layoutBase = {{
    margin: {{ t: 10, r: 30, b: 40, l: 160 }},
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: {{ family: "Geist, sans-serif", color: "#2C261F", size: 12 }},
  }};
  Plotly.newPlot("chart-industry", [{json.dumps(plotly_data_bar)}], {{
    ...layoutBase,
    xaxis: {{ title: "Revenue at Risk ($)", tickformat: ",.0f" }},
    yaxis: {{ automargin: true }},
  }}, {{ displayModeBar: false, responsive: true }});

  Plotly.newPlot("chart-heatmap", [{json.dumps(plotly_data_heatmap)}], {{
    ...layoutBase,
    margin: {{ t: 10, r: 30, b: 40, l: 90 }},
    xaxis: {{ side: "bottom" }},
    yaxis: {{ autorange: "reversed" }},
  }}, {{ displayModeBar: false, responsive: true }});
</script>
</body>
</html>
"""

    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
    HTML_OUT.write_text(html)
    print(f"Wrote dashboard -> {HTML_OUT}")
    print(f"  KPIs: {n_at_risk} at-risk / {n_total_opps} total / ${total_rar:,} RAR / {int(avg_conf*100)}% avg conf")


def main() -> int:
    rows = _load_rows()
    _dump_json(rows)
    _build_dashboard(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
