"""
Read data/opportunity-results.csv and build:
  1. walking-deck-v2/api/opportunity-results.json   (optional tool data source)
  2. walking-deck-v2/opportunities.html              (interactive Plotly BI view)

CentralReach-branded, single-purpose BI page (no marketing prose). The
"Opportunity Discovery — Signal Fusion" lens: expansion opportunities the AI
surfaced by combining signals that normally sit in separate silos.

Self-contained HTML (Plotly CDN, no build step), deployed as a static asset.

Usage:
    python scripts/build_opportunity_dashboard.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path


CSV_PATH = Path("data/opportunity-results.csv")
JSON_OUT = Path.home() / ".openclaw/workspace-shared/walking-deck-v2/api/opportunity-results.json"
HTML_OUT = Path.home() / ".openclaw/workspace-shared/walking-deck-v2/opportunities.html"

TYPE_LABEL = {
    "tier_upgrade": "Tier upgrade",
    "module_expansion": "Module expansion",
    "seat_expansion": "Seat expansion",
    "multi_site": "Multi-site rollout",
    "services_attach": "Services / training attach",
}


def _load_rows() -> list[dict]:
    path = Path(__file__).resolve().parents[1] / CSV_PATH
    with path.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("account_arr", "estimated_value", "num_signals", "num_reasons"):
            try:
                r[k] = int(float(r.get(k, 0) or 0))
            except (ValueError, TypeError):
                r[k] = 0
        try:
            r["confidence"] = float(r.get("confidence", 0) or 0)
        except (ValueError, TypeError):
            r["confidence"] = 0.0
        try:
            r["_signals"] = json.loads(r.get("signals_fused_json") or "[]")
        except (ValueError, TypeError):
            r["_signals"] = []
        r["_sources"] = [s for s in (r.get("sources") or "").split("|") if s]
    return rows


def _dump_json(rows: list[dict]) -> None:
    JSON_OUT.parent.mkdir(parents=True, exist_ok=True)
    slim = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    JSON_OUT.write_text(json.dumps(slim, indent=2, default=str))
    print(f"Wrote {len(slim)} rows -> {JSON_OUT}")


def _build(rows: list[dict]) -> None:
    n_opps = len(rows)
    n_accounts = len({r["account_id"] for r in rows})
    total_value = sum(int(r["estimated_value"]) for r in rows)
    avg_conf = sum(float(r["confidence"]) for r in rows) / max(n_opps, 1)

    # Chart 1 — estimated expansion $ by opportunity type
    by_type: dict[str, float] = {}
    for r in rows:
        t = TYPE_LABEL.get(r["opportunity_type"], r["opportunity_type"])
        by_type[t] = by_type.get(t, 0.0) + float(r["estimated_value"])
    t_keys = sorted(by_type, key=lambda k: by_type[k])
    t_vals = [int(by_type[k]) for k in t_keys]

    # Chart 2 — which siloed source most often hides an opportunity
    src_counter: Counter = Counter()
    for r in rows:
        for s in r["_sources"]:
            src_counter[s] += 1
    src_keys = [s for s, _ in src_counter.most_common()]
    src_vals = [src_counter[s] for s in src_keys]

    # Table — top opportunities by estimated value
    top = sorted(rows, key=lambda r: int(r["estimated_value"]), reverse=True)[:12]

    def src_pills(srcs: list[str]) -> str:
        return "".join(f'<span class="src-pill">{s}</span>' for s in srcs)

    top_rows_html = "\n".join(
        f"""<tr>
            <td class="acct">{r['account_name']}</td>
            <td>{TYPE_LABEL.get(r['opportunity_type'], r['opportunity_type'])}</td>
            <td style="text-align:right;">${int(r['estimated_value']):,}</td>
            <td style="text-align:right;">{int(r['confidence'] * 100)}%</td>
            <td>{src_pills(r['_sources'])}</td>
            <td class="why">{r['why_missed'][:240]}{'…' if len(r['why_missed']) > 240 else ''}</td>
        </tr>"""
        for r in top
    )

    bar_type = {
        "type": "bar", "orientation": "h", "x": t_vals, "y": t_keys,
        "marker": {"color": "#2274D8"},
        "text": [f"${v:,}" for v in t_vals], "textposition": "outside",
        "hovertemplate": "<b>%{y}</b><br>Est. expansion: $%{x:,}<extra></extra>",
    }
    bar_src = {
        "type": "bar", "x": src_keys, "y": src_vals,
        "marker": {"color": "#00C4B3"},
        "text": src_vals, "textposition": "outside",
        "hovertemplate": "<b>%{x}</b><br>Contributes to %{y} discovered opps<extra></extra>",
    }

    # Self-contained CentralReach-branded HTML (Plotly via CDN)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Opportunity Discovery · CentralReach AI Demo · Mike Cutillo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Expansion opportunities surfaced by fusing siloed signals across ABA-clinic accounts. Built by Mike Cutillo for CentralReach.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --cr-blue:#2274D8; --cr-blue-deep:#1D63B8; --cr-cyan:#4AC1E0; --cr-teal:#00C4B3; --cr-navy:#00112C;
    --cr-body:#595959; --cr-sub:#333333; --cr-border:#E6E6E6; --cr-border-2:#D5D5D5;
    --cr-tint-cyan:#EDF9FC; --cr-white:#FFFFFF;
    --font:"Inter",Arial,system-ui,sans-serif;
  }}
  * {{ box-sizing:border-box; }}
  html,body {{ margin:0; padding:0; }}
  body {{ background:var(--cr-white); color:var(--cr-body); font-family:var(--font); font-size:16px; line-height:1.6; -webkit-font-smoothing:antialiased; }}
  a {{ color:var(--cr-blue); text-decoration:none; }}
  a:hover {{ color:var(--cr-blue-deep); }}
  .topbar {{ display:flex; align-items:flex-start; justify-content:space-between; gap:18px; padding:18px 28px; max-width:1240px; margin:0 auto; border-bottom:1px solid var(--cr-border); }}
  .idblock {{ display:flex; flex-direction:column; gap:5px; }}
  .contact {{ font-size:12px; color:#8A8A8A; }}
  .contact a {{ color:var(--cr-body); }}
  .contact a:hover {{ color:var(--cr-blue); }}
  .verify {{ font-size:13px; color:#8A8A8A; margin:12px 0 0; }}
  .verify a {{ color:var(--cr-blue); font-weight:600; }}
  .brand {{ display:flex; align-items:baseline; gap:12px; }}
  .brand .name {{ font-weight:700; color:#000; font-size:18px; letter-spacing:-0.01em; }}
  .brand .tag {{ font-size:11px; font-weight:600; letter-spacing:0.12em; text-transform:uppercase; color:var(--cr-blue); background:var(--cr-tint-cyan); padding:4px 10px; border-radius:100px; }}
  .navlinks {{ display:flex; gap:10px; flex-wrap:wrap; justify-content:flex-end; }}
  .pill {{ display:inline-flex; align-items:center; gap:8px; padding:11px 22px; border-radius:100px; font-family:var(--font); font-size:14px; font-weight:600; cursor:pointer; transition:all 0.2s ease; border:2px solid transparent; white-space:nowrap; }}
  .pill--solid {{ background:var(--cr-blue); color:#fff; }}
  .pill--solid:hover {{ background:var(--cr-blue-deep); color:#fff; }}
  .pill--ghost {{ background:#fff; border-color:var(--cr-blue); color:var(--cr-blue); }}
  .pill--ghost:hover {{ background:var(--cr-tint-cyan); color:var(--cr-blue-deep); }}
  .dash {{ max-width:1240px; margin:0 auto; padding:46px 28px 60px; }}
  .head h1 {{ font-size:clamp(30px,4.4vw,46px); line-height:1.1; color:#000; font-weight:700; letter-spacing:-0.012em; margin:0; }}
  .head p {{ color:var(--cr-body); font-size:17px; margin:14px 0 30px; max-width:80ch; }}
  .kpi-row {{ display:grid; grid-template-columns:repeat(4,1fr); gap:18px; margin-bottom:26px; }}
  @media (max-width:940px) {{ .kpi-row {{ grid-template-columns:repeat(2,1fr); }} }}
  @media (max-width:520px) {{ .kpi-row {{ grid-template-columns:1fr; }} }}
  .kpi {{ background:#fff; border:1px solid var(--cr-border); border-radius:14px; padding:22px; box-shadow:0 1px 6px 2px rgba(0,17,44,0.05); }}
  .kpi .label {{ font-size:12px; font-weight:600; letter-spacing:0.1em; text-transform:uppercase; color:var(--cr-body); }}
  .kpi .value {{ font-size:38px; font-weight:700; line-height:1.1; margin-top:8px; color:#000; letter-spacing:-0.02em; }}
  .kpi .value .sym {{ color:var(--cr-blue); }}
  .kpi .sub {{ font-size:12px; color:#8A8A8A; margin-top:6px; }}
  .chart-row {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; margin-bottom:26px; }}
  @media (max-width:880px) {{ .chart-row {{ grid-template-columns:1fr; }} }}
  .chart-card,.table-card {{ background:#fff; border:1px solid var(--cr-border); border-radius:14px; padding:22px; box-shadow:0 1px 6px 2px rgba(0,17,44,0.05); }}
  .chart-card h3,.table-card h3 {{ font-size:13px; font-weight:700; letter-spacing:0.1em; text-transform:uppercase; color:var(--cr-sub); margin:0 0 14px; }}
  .table-scroll {{ overflow-x:auto; -webkit-overflow-scrolling:touch; margin:0 -22px; padding:0 22px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; min-width:720px; }}
  th {{ text-align:left; padding:10px 12px; border-bottom:2px solid var(--cr-border-2); font-size:11px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:var(--cr-body); }}
  td {{ padding:13px 12px; border-bottom:1px solid var(--cr-border); vertical-align:top; color:var(--cr-sub); }}
  td.acct {{ font-weight:600; color:#000; }}
  td.why {{ color:var(--cr-body); font-size:13px; line-height:1.5; }}
  .src-pill {{ display:inline-block; padding:3px 10px; margin:0 5px 5px 0; border-radius:100px; font-size:11px; font-weight:600; letter-spacing:0.02em; background:var(--cr-tint-cyan); color:var(--cr-blue-deep); }}
  .footer {{ font-size:12.5px; color:#8A8A8A; margin-top:34px; padding-top:18px; border-top:1px solid var(--cr-border); }}
  .footer a {{ color:var(--cr-body); }}
  .footer code {{ font-family:ui-monospace,Menlo,monospace; font-size:12px; color:var(--cr-sub); }}
  @media (max-width:600px) {{ .topbar {{ padding:16px 20px; flex-direction:column; gap:14px; }} .navlinks {{ justify-content:flex-start; }} .dash {{ padding:32px 20px 60px; }} .head h1 {{ font-size:30px; }} .table-scroll {{ margin:0 -20px; padding:0 20px; }} }}
</style>
</head>
<body>

<div class="topbar">
  <div class="idblock">
    <a class="brand" href="/dashboard">
      <span class="name">Mike Cutillo</span>
      <span class="tag">CentralReach AI Demo</span>
    </a>
    <div class="contact"><a href="https://linkedin.com/in/michaelcutillo">LinkedIn</a> · <a href="https://github.com/mikecutillo">GitHub</a> · <a href="tel:+17326870188">(732)&nbsp;687-0188</a></div>
  </div>
  <nav class="navlinks">
    <a class="pill pill--ghost" href="/dashboard">Dashboard</a>
    <a class="pill pill--ghost" href="/chat">Chat</a>
    <a class="pill pill--solid" href="/opportunities" aria-current="page">Opportunities</a>
    <a class="pill pill--ghost" href="/data">Data</a>
  </nav>
</div>

<main class="dash">

  <header class="head">
    <h1>Opportunity Discovery — Signal Fusion</h1>
    <p>Expansion opportunities surfaced by fusing siloed signals across {n_accounts} ABA-clinic accounts.</p>
    <p class="verify">Verify independently — <a href="https://github.com/mikecutillo/centralreach-bot-demo">read the code</a> · <a href="https://centralreach-bot-demo.vercel.app/api/triage">hit the live API</a> · <a href="/chat">interrogate the bot</a> · <a href="/data">see the raw records</a></p>
  </header>

  <section class="kpi-row">
    <div class="kpi">
      <div class="label">Opportunities Discovered</div>
      <div class="value">{n_opps}</div>
      <div class="sub">across {n_accounts} accounts, none in pipeline</div>
    </div>
    <div class="kpi">
      <div class="label">Est. Expansion Surfaced</div>
      <div class="value"><span class="sym">$</span>{total_value:,}</div>
      <div class="sub">net-new, fused from siloed signals</div>
    </div>
    <div class="kpi">
      <div class="label">Avg Confidence</div>
      <div class="value">{int(avg_conf * 100)}<span class="sym">%</span></div>
      <div class="sub">LLM self-reported</div>
    </div>
    <div class="kpi">
      <div class="label">Min Sources Fused</div>
      <div class="value">2<span class="sym">+</span></div>
      <div class="sub">schema-enforced per discovery</div>
    </div>
  </section>

  <section class="chart-row">
    <div class="chart-card">
      <h3>Est. Expansion · by Opportunity Type</h3>
      <div id="chart-type" style="width:100%; height:300px;"></div>
    </div>
    <div class="chart-card">
      <h3>Which Silo Hides the Signal · contribution count</h3>
      <div id="chart-src" style="width:100%; height:300px;"></div>
    </div>
  </section>

  <section class="table-card">
    <h3>Discovered Opportunities · sources fused + why it was missed</h3>
    <div class="table-scroll">
    <table>
      <thead>
        <tr>
          <th>Account</th>
          <th>Opportunity</th>
          <th style="text-align:right;">Est. Value</th>
          <th style="text-align:right;">Confidence</th>
          <th>Signals Fused</th>
          <th>Why It Was Missed</th>
        </tr>
      </thead>
      <tbody>
{top_rows_html}
      </tbody>
    </table>
    </div>
  </section>

  <div class="footer">
    Built with <a href="https://plotly.com">Plotly</a>. Generated by the OpportunityAgent
    (<code>src/llm_agent.py</code>) over {n_accounts}+ ABA-clinic accounts; schema
    enforces ≥2 distinct sources per discovery (<code>src/ontology.py</code>).
    <span style="display:inline-block; margin-left:6px; padding-left:10px; border-left:1px solid var(--cr-border);">
      Built by Mike Cutillo · <a href="https://linkedin.com/in/michaelcutillo">LinkedIn</a> · <a href="https://github.com/mikecutillo">GitHub</a> · <a href="tel:+17326870188">(732)&nbsp;687-0188</a> · <a href="/">portfolio ↗</a>
    </span>
  </div>
</main>

<script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
<script>
  const layoutBase = {{
    margin: {{ t: 10, r: 40, b: 40, l: 170 }},
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: {{ family: "Inter, sans-serif", color: "#333333", size: 12 }},
  }};
  Plotly.newPlot("chart-type", [{json.dumps(bar_type)}], {{
    ...layoutBase,
    xaxis: {{ title: "Est. Expansion ($)", tickformat: ",.0f", gridcolor: "#E6E6E6", zerolinecolor: "#D5D5D5" }},
    yaxis: {{ automargin: true }},
  }}, {{ displayModeBar: false, responsive: true }});

  Plotly.newPlot("chart-src", [{json.dumps(bar_src)}], {{
    ...layoutBase,
    margin: {{ t: 10, r: 30, b: 40, l: 50 }},
    xaxis: {{ title: "" }},
    yaxis: {{ title: "Discovered opps", automargin: true, gridcolor: "#E6E6E6" }},
  }}, {{ displayModeBar: false, responsive: true }});
</script>
</body>
</html>
"""

    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
    HTML_OUT.write_text(html)
    print(f"Wrote opportunity dashboard -> {HTML_OUT}")
    print(f"  {n_opps} opps / {n_accounts} accounts / ${total_value:,} est. expansion / "
          f"{int(avg_conf*100)}% avg conf")


def main() -> int:
    rows = _load_rows()
    _dump_json(rows)
    _build(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
