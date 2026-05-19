"""
Read data/triage-results.csv and build:
  1. walking-deck-v2/api/triage-results.json   (the chatbot tool data source)
  2. walking-deck-v2/dashboard.html             (interactive Plotly dashboard)
  3. walking-deck-v2/data.html                  (raw record <-> AI verdict provenance)

CentralReach-branded, single-purpose BI pages (no marketing prose). The
data.html page exists so a viewer with no Salesforce access can audit the
chain themselves: raw CRM record on the left, AI verdict on the right.

Self-contained HTML (Plotly CDN, no build step), deployed as static assets.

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
DATA_OUT = Path.home() / ".openclaw/workspace-shared/walking-deck-v2/data.html"


# ---- shared chrome ---------------------------------------------------------

# CSS shared by dashboard.html and data.html (CentralReach brand).
# NOTE: this string is interpolated into an f-string template, so every
# literal CSS brace is doubled.
SHARED_CSS = """
  :root {
    --cr-blue:#2274D8; --cr-blue-deep:#1D63B8; --cr-cyan:#4AC1E0; --cr-navy:#00112C;
    --cr-body:#595959; --cr-sub:#333333; --cr-border:#E6E6E6; --cr-border-2:#D5D5D5;
    --cr-tint-cyan:#EDF9FC; --cr-tint-gray:#F7F6F6; --cr-white:#FFFFFF;
    --font:"Inter",Arial,system-ui,sans-serif;
  }
  * { box-sizing:border-box; }
  html,body { margin:0; padding:0; }
  body { background:var(--cr-white); color:var(--cr-body); font-family:var(--font); font-size:16px; line-height:1.6; -webkit-font-smoothing:antialiased; }
  a { color:var(--cr-blue); text-decoration:none; }
  a:hover { color:var(--cr-blue-deep); }
  .wrap { max-width:1176px; margin:0 auto; padding:0 28px; }
  .topbar { display:flex; align-items:flex-start; justify-content:space-between; gap:18px; padding:18px 28px; max-width:1176px; margin:0 auto; border-bottom:1px solid var(--cr-border); }
  .idblock { display:flex; flex-direction:column; gap:5px; }
  .brand { display:flex; align-items:baseline; gap:12px; }
  .brand .name { font-weight:700; color:#000; font-size:18px; letter-spacing:-0.01em; }
  .brand .tag { font-size:11px; font-weight:600; letter-spacing:0.12em; text-transform:uppercase; color:var(--cr-blue); background:var(--cr-tint-cyan); padding:4px 10px; border-radius:100px; }
  .contact { font-size:12px; color:#8A8A8A; }
  .contact a { color:var(--cr-body); }
  .contact a:hover { color:var(--cr-blue); }
  .navlinks { display:flex; gap:10px; flex-wrap:wrap; justify-content:flex-end; }
  .pill { display:inline-flex; align-items:center; gap:8px; padding:11px 22px; border-radius:100px; font-family:var(--font); font-size:14px; font-weight:600; cursor:pointer; transition:all 0.2s ease; border:2px solid transparent; white-space:nowrap; }
  .pill--solid { background:var(--cr-blue); color:#fff; }
  .pill--solid:hover { background:var(--cr-blue-deep); color:#fff; }
  .pill--ghost { background:#fff; border-color:var(--cr-blue); color:var(--cr-blue); }
  .pill--ghost:hover { background:var(--cr-tint-cyan); color:var(--cr-blue-deep); }
  .head { padding:42px 0 6px; }
  .head h1 { font-size:clamp(30px,4.4vw,46px); line-height:1.1; color:#000; font-weight:700; letter-spacing:-0.012em; margin:0; }
  .head p { color:var(--cr-body); font-size:17px; margin:14px 0 0; max-width:80ch; }
  .verify { font-size:13px; color:#8A8A8A; margin:12px 0 0; }
  .verify a { color:var(--cr-blue); font-weight:600; }
  .risk-pill { display:inline-block; padding:4px 11px; border-radius:100px; font-size:11px; font-weight:700; letter-spacing:0.05em; }
  .risk-low { background:var(--cr-tint-cyan); color:var(--cr-blue-deep); }
  .risk-moderate { background:#D6EAF8; color:var(--cr-blue-deep); }
  .risk-high { background:var(--cr-cyan); color:var(--cr-navy); }
  .risk-critical { background:var(--cr-blue); color:#fff; }
  .footer { font-size:12.5px; color:#8A8A8A; padding:30px 0 60px; border-top:1px solid var(--cr-border); }
  .footer a { color:var(--cr-body); }
  .footer code { font-family:ui-monospace,Menlo,monospace; font-size:12px; color:var(--cr-sub); }
  @media (max-width:600px) { .wrap { padding:0 20px; } .topbar { padding:16px 20px; flex-direction:column; gap:14px; } .navlinks { justify-content:flex-start; } .head { padding:30px 0 4px; } .head h1 { font-size:30px; } }
"""

CONTACT_HTML = (
    '<a href="https://linkedin.com/in/michaelcutillo">LinkedIn</a> · '
    '<a href="https://github.com/mikecutillo">GitHub</a> · '
    '<a href="tel:+17326870188">(732)&nbsp;687-0188</a>'
)


def _topbar(active: str) -> str:
    """active in {dashboard, chat, opportunities, data}"""
    items = [
        ("dashboard", "/dashboard", "Dashboard"),
        ("chat", "/chat", "Chat"),
        ("opportunities", "/opportunities", "Opportunities"),
        ("data", "/data", "Data"),
    ]
    links = []
    for key, href, label in items:
        if key == active:
            links.append(f'<a class="pill pill--solid" href="{href}" aria-current="page">{label}</a>')
        else:
            links.append(f'<a class="pill pill--ghost" href="{href}">{label}</a>')
    nav = "\n    ".join(links)
    return f"""<div class="topbar">
  <div class="idblock">
    <a class="brand" href="/dashboard">
      <span class="name">Mike Cutillo</span>
      <span class="tag">CentralReach AI Demo</span>
    </a>
    <div class="contact">{CONTACT_HTML}</div>
  </div>
  <nav class="navlinks">
    {nav}
  </nav>
</div>"""


def _verify_strip(here: str) -> str:
    """here in {dashboard, data} — points elsewhere so it is always actionable."""
    cross = (
        '<a href="/data">see the raw records</a>'
        if here != "data"
        else '<a href="/dashboard">back to the dashboard</a>'
    )
    return (
        '<p class="verify">Verify independently — '
        '<a href="https://github.com/mikecutillo/centralreach-bot-demo">read the code</a> · '
        '<a href="https://centralreach-bot-demo.vercel.app/api/triage">hit the live API</a> · '
        '<a href="/chat">interrogate the bot</a> · '
        f'{cross}</p>'
    )


FOOTER_BUILT_BY = (
    '<span style="display:inline-block; margin-left:6px; padding-left:10px; '
    'border-left:1px solid var(--cr-border);">'
    'Built by Mike Cutillo · '
    '<a href="https://linkedin.com/in/michaelcutillo">LinkedIn</a> · '
    '<a href="https://github.com/mikecutillo">GitHub</a> · '
    '<a href="tel:+17326870188">(732)&nbsp;687-0188</a> · '
    '<a href="/">portfolio ↗</a></span>'
)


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
    n_accounts = len({r["account_id"] for r in rows})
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

    # Plotly traces — CentralReach palette
    plotly_data_bar = {
        "type": "bar",
        "orientation": "h",
        "x": rar_values,
        "y": industries,
        "marker": {"color": "#2274D8"},
        "text": [f"${v:,}" for v in rar_values],
        "textposition": "outside",
        "hovertemplate": "<b>%{y}</b><br>Revenue at risk: $%{x:,}<extra></extra>",
    }
    plotly_data_heatmap = {
        "type": "heatmap",
        "z": heatmap_z,
        "x": stages,
        "y": risk_levels,
        "colorscale": [[0, "#EDF9FC"], [0.3, "#9BD4E8"], [0.65, "#2274D8"], [1.0, "#00112C"]],
        "showscale": True,
        "hovertemplate": "Risk: <b>%{y}</b><br>Stage: <b>%{x}</b><br>Count: %{z}<extra></extra>",
    }

    top10_rows_html = "\n".join(
        f"""<tr>
            <td class="acct">{r['account_name']}</td>
            <td>{r['opp_name']}</td>
            <td><span class="risk-pill risk-{r['risk_level']}">{r['risk_level'].upper()}</span></td>
            <td style="text-align: right;">${int(r['revenue_at_risk']):,}</td>
            <td style="text-align: right;">{int(r['confidence'] * 100)}%</td>
            <td class="reason">{r['primary_reason'][:220]}{'…' if len(r['primary_reason']) > 220 else ''}</td>
        </tr>"""
        for r in top10
    )

    topbar = _topbar("dashboard")
    verify = _verify_strip("dashboard")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Pipeline Risk · CentralReach AI Demo · Mike Cutillo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="At-risk renewal pipeline, AI-flagged across ABA-clinic accounts. Built by Mike Cutillo for CentralReach.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{SHARED_CSS}
  .dash {{ padding:26px 0 60px; }}
  .kpi-row {{ display:grid; grid-template-columns:repeat(3,1fr); gap:18px; margin:24px 0 26px; }}
  @media (max-width:760px) {{ .kpi-row {{ grid-template-columns:1fr; }} }}
  .kpi {{ background:#fff; border:1px solid var(--cr-border); border-radius:14px; padding:24px; box-shadow:0 1px 6px 2px rgba(0,17,44,0.05); }}
  .kpi .label {{ font-size:12px; font-weight:600; letter-spacing:0.12em; text-transform:uppercase; color:var(--cr-body); }}
  .kpi .value {{ font-size:42px; font-weight:700; line-height:1.1; margin-top:8px; color:#000; letter-spacing:-0.02em; }}
  .kpi .value .sym {{ color:var(--cr-blue); }}
  .kpi .sub {{ font-size:12.5px; color:#8A8A8A; margin-top:6px; }}
  .chart-row {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; margin-bottom:26px; }}
  @media (max-width:880px) {{ .chart-row {{ grid-template-columns:1fr; }} }}
  .chart-card,.table-card {{ background:#fff; border:1px solid var(--cr-border); border-radius:14px; padding:22px; box-shadow:0 1px 6px 2px rgba(0,17,44,0.05); }}
  .chart-card h3,.table-card h3 {{ font-size:13px; font-weight:700; letter-spacing:0.1em; text-transform:uppercase; color:var(--cr-sub); margin:0 0 14px; }}
  .table-scroll {{ overflow-x:auto; -webkit-overflow-scrolling:touch; margin:0 -22px; padding:0 22px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; min-width:620px; }}
  th {{ text-align:left; padding:10px 12px; border-bottom:2px solid var(--cr-border-2); font-size:11px; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; color:var(--cr-body); }}
  td {{ padding:13px 12px; border-bottom:1px solid var(--cr-border); vertical-align:top; color:var(--cr-sub); }}
  td.acct {{ font-weight:600; color:#000; }}
  td.reason {{ color:var(--cr-body); font-size:13px; line-height:1.5; }}
  @media (max-width:600px) {{ .table-scroll {{ margin:0 -20px; padding:0 20px; }} }}
</style>
</head>
<body>

{topbar}

<div class="wrap">
  <header class="head">
    <h1>Pipeline Risk — At-Risk Renewals</h1>
    <p>AI-flagged renewal risk across {n_accounts} ABA-clinic accounts, ranked by revenue at risk.</p>
    {verify}
  </header>

  <main class="dash">
    <section class="kpi-row">
      <div class="kpi">
        <div class="label">At-risk Opportunities</div>
        <div class="value">{n_at_risk}</div>
        <div class="sub">of {n_total_opps} open opportunities</div>
      </div>
      <div class="kpi">
        <div class="label">Revenue at Risk</div>
        <div class="value"><span class="sym">$</span>{total_rar:,}</div>
        <div class="sub">weighted by risk-level &amp; gap to close</div>
      </div>
      <div class="kpi">
        <div class="label">Avg Confidence</div>
        <div class="value">{int(avg_conf * 100)}<span class="sym">%</span></div>
        <div class="sub">LLM self-reported</div>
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
      <h3>Top 10 At-Risk Opportunities · with cited reasons</h3>
      <div class="table-scroll">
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
      </div>
    </section>
  </main>

  <div class="footer">
    Built with <a href="https://plotly.com">Plotly</a>. Same data (<code>data/triage-results.csv</code>) also feeds the
    <a href="https://github.com/mikecutillo/centralreach-bot-demo/blob/main/tableau/CentralReach-Triage-Dashboard.twbx">Tableau workbook</a> in the repo.
    Generated {n_total_opps} rows from {n_accounts} ABA-clinic accounts.
    {FOOTER_BUILT_BY}
  </div>
</div>

<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
<script>
  const layoutBase = {{
    margin: {{ t: 10, r: 30, b: 40, l: 160 }},
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: {{ family: "Inter, sans-serif", color: "#333333", size: 12 }},
  }};
  Plotly.newPlot("chart-industry", [{json.dumps(plotly_data_bar)}], {{
    ...layoutBase,
    xaxis: {{ title: "Revenue at Risk ($)", tickformat: ",.0f", gridcolor: "#E6E6E6", zerolinecolor: "#D5D5D5" }},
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


def _build_data_page(rows: list[dict]) -> None:
    """Provenance page: raw Salesforce record <-> AI verdict, side by side.
    Picks the highest-exposure at-risk accounts plus the healthiest cleared
    ones, so a viewer can see the AI both flags risk AND clears healthy deals.
    """
    at_risk = sorted([r for r in rows if r["at_risk"]],
                     key=lambda r: int(r["revenue_at_risk"]), reverse=True)[:4]
    healthy = sorted([r for r in rows if not r["at_risk"]],
                     key=lambda r: int(r["account_health_score"]), reverse=True)[:2]
    sample = at_risk + healthy

    def card(r: dict) -> str:
        risk_yes = "Yes" if r["at_risk"] else "No"
        return f"""<div class="acct-card">
      <div class="ac-head">
        <span class="nm">{r['account_name']}</span>
        <span class="meta">{r['account_industry']} · ARR ${int(r['account_arr']):,} · Health {int(r['account_health_score'])}/100</span>
      </div>
      <div class="cmp">
        <div class="col src">
          <h4>Salesforce record · what the AI read</h4>
          <div class="fld"><span class="k">Opportunity</span><span class="v">{r['opp_name']}</span></div>
          <div class="fld"><span class="k">Stage</span><span class="v">{r['opp_stage']}</span></div>
          <div class="fld"><span class="k">Amount</span><span class="v">${int(r['opp_amount']):,}</span></div>
          <div class="fld"><span class="k">Win probability</span><span class="v">{int(r['opp_probability'])}%</span></div>
          <div class="fld"><span class="k">Days in stage</span><span class="v">{int(r['opp_days_in_stage'])}</span></div>
          <div class="fld"><span class="k">Close date</span><span class="v">{r.get('opp_close_date', '—') or '—'}</span></div>
        </div>
        <div class="col ai">
          <h4>AI verdict · what it concluded</h4>
          <div class="fld"><span class="k">At risk?</span><span class="v">{risk_yes}</span></div>
          <div class="fld"><span class="k">Risk level</span><span class="v"><span class="risk-pill risk-{r['risk_level']}">{r['risk_level'].upper()}</span></span></div>
          <div class="fld"><span class="k">Confidence</span><span class="v">{int(r['confidence'] * 100)}%</span></div>
          <div class="fld"><span class="k">Revenue at risk</span><span class="v">${int(r['revenue_at_risk']):,}</span></div>
          <div class="reasonbox"><strong>Why:</strong> {r['primary_reason']}</div>
          <div class="reasonbox"><strong>Suggested next step:</strong> {r['suggested_next_step']}</div>
        </div>
      </div>
    </div>"""

    cards_html = "\n".join(card(r) for r in sample)
    n_accounts = len({r["account_id"] for r in rows})
    topbar = _topbar("data")
    verify = _verify_strip("data")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Data &amp; Provenance · CentralReach AI Demo · Mike Cutillo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="The raw Salesforce records the AI read, next to the verdict it produced. Audit the chain yourself.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{SHARED_CSS}
  .body {{ padding:24px 0 60px; }}
  .prov {{ font-size:13.5px; color:var(--cr-sub); margin:22px 0 28px; padding:16px 20px; background:var(--cr-tint-cyan); border:1px solid #CBE9F3; border-left:4px solid var(--cr-blue); border-radius:10px; }}
  .acct-card {{ background:#fff; border:1px solid var(--cr-border); border-radius:14px; box-shadow:0 1px 6px 2px rgba(0,17,44,0.05); margin-bottom:18px; overflow:hidden; }}
  .ac-head {{ padding:16px 22px; border-bottom:1px solid var(--cr-border); display:flex; justify-content:space-between; align-items:baseline; gap:12px; flex-wrap:wrap; }}
  .ac-head .nm {{ font-weight:700; color:#000; font-size:17px; }}
  .ac-head .meta {{ font-size:12.5px; color:#8A8A8A; }}
  .cmp {{ display:grid; grid-template-columns:1fr 1fr; }}
  @media (max-width:760px) {{ .cmp {{ grid-template-columns:1fr; }} }}
  .col {{ padding:18px 22px; }}
  .col + .col {{ border-left:1px solid var(--cr-border); }}
  @media (max-width:760px) {{ .col + .col {{ border-left:0; border-top:1px solid var(--cr-border); }} }}
  .col h4 {{ margin:0 0 10px; font-size:11px; font-weight:700; letter-spacing:0.1em; text-transform:uppercase; }}
  .col.src h4 {{ color:var(--cr-sub); }}
  .col.ai h4 {{ color:var(--cr-blue); }}
  .fld {{ display:flex; justify-content:space-between; gap:14px; padding:7px 0; font-size:13.5px; border-bottom:1px dashed var(--cr-border); }}
  .fld .k {{ color:#8A8A8A; }}
  .fld .v {{ color:var(--cr-sub); font-weight:600; text-align:right; }}
  .reasonbox {{ margin-top:12px; font-size:13px; line-height:1.55; color:var(--cr-body); }}
  .reasonbox strong {{ color:var(--cr-sub); }}
</style>
</head>
<body>

{topbar}

<div class="wrap">
  <header class="head">
    <h1>Data &amp; Provenance</h1>
    <p>The raw Salesforce record the AI read — next to the verdict it produced. Audit the chain yourself.</p>
    {verify}
  </header>

  <main class="body">
    <div class="prov">
      Pipeline: a Salesforce org seeded with synthetic but realistic ABA-clinic accounts ({n_accounts} accounts) → an LLM reads each Account ↔ Opportunity graph → the verdicts below. No real customer data. Every number on the dashboard traces back to a record like these; the same rows are queryable at the <a href="https://centralreach-bot-demo.vercel.app/api/triage">live API</a> and in the <a href="https://github.com/mikecutillo/centralreach-bot-demo">public code</a>.
    </div>
{cards_html}
  </main>

  <div class="footer">
    Showing {len(sample)} representative accounts of {n_accounts}. Full set: <a href="https://centralreach-bot-demo.vercel.app/api/triage">/api/triage</a> (JSON) · <a href="/dashboard">dashboard</a>.
    {FOOTER_BUILT_BY}
  </div>
</div>
</body>
</html>
"""

    DATA_OUT.parent.mkdir(parents=True, exist_ok=True)
    DATA_OUT.write_text(html)
    print(f"Wrote data page -> {DATA_OUT}  ({len(sample)} accounts shown)")


def main() -> int:
    rows = _load_rows()
    _dump_json(rows)
    _build_dashboard(rows)
    _build_data_page(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
