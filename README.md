# centralreach-bot-demo

An LLM that reads from and writes to Salesforce. The bot pulls an Account's full context (Contacts, Opportunities, Activities), reasons over it with Claude, identifies at-risk Opportunities with cited evidence, and proposes specific Salesforce writes — which a human approves before anything changes in the CRM.

Built against the [CentralReach AI Automation & CRM Integration Engineer JD](https://www.centralreach.com/careers).

**Live demo:** `POST https://centralreach-bot-demo.vercel.app/api/triage` with body `{"account": "Acme ABA Clinic"}`

## How it works

```
$ python -m src.cli triage --account "Acme ABA Clinic"
```

1. **Read** the Account graph from Salesforce — Account + Contacts + open Opportunities + last 90 days of Activities.
2. **Build** a prompt that walks the entity graph as a tree, not a flat field dump. The LLM sees relationships (Contact-belongs-to-Account, Activity-on-Opportunity), not just a bag of attributes.
3. **Call** Claude with the prompt + a strict JSON output schema.
4. **Parse + validate** the LLM's response against Pydantic models. Reject empty explanations, invalid stage names, missing fields.
5. **Score** each open Opportunity: at_risk yes/no, risk_level enum, confidence float, reasons array (non-empty), suggested next step.
6. **Propose** Salesforce writes — typically a follow-up Task on the at-risk Opp, possibly a Probability adjustment on the Opp itself.
7. **Confirm** each write with the human before executing. No autonomous writes.
8. **Write** confirmed actions to Salesforce via the REST API. Print the new record IDs.

## Repo structure

```
centralreach-bot-demo/
├── src/
│   ├── ontology.py        # Pydantic types: Account, Contact, Opportunity,
│   │                      # Activity, AccountGraph, RiskScore, ProposedWrite,
│   │                      # TriageDecision. The "knowledge-based AI" layer.
│   ├── sfdc_client.py     # simple-salesforce wrapper: read_account_graph,
│   │                      # write_activity, update_opportunity
│   ├── llm_agent.py       # AnthropicProvider + TriageAgent. JSON parse with
│   │                      # 3-tier fallback for robustness.
│   ├── prompts.py         # System prompt teaching the ontology + the JSON
│   │                      # output schema. build_triage_prompt() walks the
│   │                      # AccountGraph into a tree-shaped prompt.
│   └── cli.py             # Typer entrypoint — list-accounts, triage commands
├── demo/
│   └── load_sample_data.py  # Idempotent seed: 6 Accounts, 18 Contacts, 7 Opps,
│                            # plus Activities designed so "Acme ABA Clinic"
│                            # has a clear at-risk signal
├── tests/                   # (Thursday: eval harness with RAGAS-shaped metrics)
├── api/                     # (Thursday: Vercel Edge mirror endpoint)
├── .env.example
├── requirements.txt
└── README.md
```

## Quick start

1. **Get a Salesforce org** (free Developer Edition or Agentforce trial at developer.salesforce.com)
2. **Get your security token** — Setup → My Personal Info → Reset My Security Token. Token arrives by email.
3. **Get an Anthropic API key** at console.anthropic.com (~$5 free credit on signup)
4. **Set up `.env`:**
   ```bash
   cd ~/Documents/centralreach-bot-demo
   cp .env.example .env
   # edit .env with your real values
   ```
5. **Install + seed:**
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python demo/load_sample_data.py
   ```
6. **Verify the seed in Salesforce UI** — Accounts tab should show 6 records.
7. **Run the bot:**
   ```bash
   python -m src.cli list-accounts                            # browse
   python -m src.cli triage --account "Acme ABA Clinic" --dry-run  # see decision, no writes
   python -m src.cli triage --account "Acme ABA Clinic"       # full flow, asks before writing
   ```

## Key design choices, explained

**Ontology-shaped prompts.** Instead of dumping `Account.Name=...; Account.ARR=...; Opp1.Stage=...; Opp1.Amount=...` into the prompt, the bot walks the entity graph and serializes the *tree*. This is what the JD means by "knowledge-based AI & ontology design": entity relationships shape how the system reasons. See [`src/prompts.py`](src/prompts.py) for the prompt builder and [`src/ontology.py`](src/ontology.py) for the Pydantic types.

**Structured output validation.** Claude returns JSON; we validate it against Pydantic before doing anything. If the model returns malformed JSON, three fallback strategies try to recover before failing. If a RiskScore has an empty `reasons[]`, Pydantic rejects it — the bot will not flag an Opp at risk without an explanation. See [`src/llm_agent.py`](src/llm_agent.py).

**Human-in-the-loop writes.** Every proposed Salesforce write is shown to the user for y/n confirmation before execution. The `--auto` flag exists for headless runs but isn't the default. An AI that writes to CRM autonomously is a churn risk; an AI that proposes and asks isn't.

**Provider-agnostic LLM client.** [`src/llm_agent.py`](src/llm_agent.py) defines an `LLMProvider` Protocol (interface). The default is Anthropic, but swapping to OpenAI or another provider means writing one new class with a `.complete()` method.

## Surface 6 — Tableau dashboard

The surface a CS team actually looks at every morning isn't a CLI or a chatbot — it's a dashboard. The same bot output that drives every other surface also feeds a Tableau workbook.

- **Artifact:** [`tableau/CentralReach-Triage-Dashboard.twbx`](tableau/CentralReach-Triage-Dashboard.twbx) — a packaged workbook with the data embedded. Open it in Tableau Desktop or the free [Tableau Reader](https://www.tableau.com/products/reader); no setup, no broken paths. Editable source: [`tableau/CentralReach-Triage-Dashboard.twb`](tableau/CentralReach-Triage-Dashboard.twb).
- **Three worksheets + a dashboard:** Revenue at Risk by Industry, Risk Level × Stage, and a Top At-Risk Opportunities table with bot-cited reasons.
- **KPIs** (from `data/triage-results.csv`, 30 synthetic ABA-clinic accounts): **23** at-risk opportunities, **$843,837** revenue at risk, **81%** average model confidence.
- **No Tableau install?** The same CSV renders a live web equivalent at [mikecutillo.vercel.app/dashboard.html](https://mikecutillo.vercel.app/dashboard.html).
- **Pipeline:** [`scripts/export_triage_csv.py`](scripts/export_triage_csv.py) runs the bot across the AccountGraphs and writes the flat CSV; [`scripts/package_tableau.py`](scripts/package_tableau.py) rewrites the workbook connection to a package-relative path and bundles the portable `.twbx`. Re-run both to refresh the artifact.

## What this demonstrates from the JD

| JD requirement | Where it lives |
|---|---|
| Multi-step AI automation across systems | `src/cli.py` — read → reason → propose → confirm → write, with state passing through Pydantic models |
| Full-stack LLM ↔ Salesforce integration | `src/sfdc_client.py` (REST API) + `src/llm_agent.py` (Anthropic SDK); CRM context flows into prompts AND structured outputs flow back into SFDC objects |
| Prompt engineering + output validation | `src/prompts.py` (ontology-shaped templates) + Pydantic schema enforcement in `src/llm_agent.py` |
| Knowledge-based AI / ontology design | `src/ontology.py` — typed entity graph with explicit relationships, serialized into prompts via tree walk |
| Surfacing AI insights in dashboards (Tableau — preferred qual) | `tableau/CentralReach-Triage-Dashboard.twbx` + `scripts/package_tableau.py`; same bot output → BI surface, plus a live Plotly mirror at `mikecutillo.vercel.app/dashboard.html` |

## Roadmap (not implemented, but discussed)

- **Eval harness** — Thursday build: ~20 test cases with hand-rolled RAGAS-shaped metrics (faithfulness, answer relevance, context precision)
- **Vercel Edge mirror** — Thursday build: deploy a read-only fixture-backed version at `mikecutillo.vercel.app/api/sfdc-bot` so the bot is reachable without local install
- **Vector retrieval over historical Activities** — phase 2 extension; would enable cross-account pattern matching ("we saw this slip pattern before in similar Healthcare Accounts")
- **N8N workflow orchestration** — phase 3; move the multi-step flow out of Python into a visual orchestration platform so non-engineers can edit the routing logic
- **Connected App + JWT bearer auth** — production auth; current dev flow uses username+password+token, which is faster to set up but not production-grade

— Mike Cutillo, May 2026
