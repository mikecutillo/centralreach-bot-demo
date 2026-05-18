# Interview Prep — CentralReach AI Automation & CRM Integration Engineer

**Interview:** Friday 2026-05-16. Holmdel, NJ hybrid. $110-125K.
**Read this Thursday night + Friday morning.**

---

## Opening 90 seconds (memorize the shape, not the words)

"Hi, I'm Mike. I'm a builder who shifted into AI engineering. The last few years I've been integrating LLMs into the kind of business systems your JD describes — Salesforce, CRMs, automation flows, BI dashboards.

When I read this JD, it lined up almost word-for-word with patterns I've already built. So instead of just talking about it, I built you a working version of the role this week. The same triage engine reads a Salesforce Account graph, reasons about churn risk with cited evidence, and writes structured follow-up tasks back — and I've exposed it through four surfaces: a Python CLI, an HTTP API, a Salesforce Lightning Web Component on the Account record, and a conversational tool-use chatbot. Plus a Tableau-ready dashboard surfacing the bot's outputs. Happy to demo any of them."

---

## Four demo surfaces (pick based on interviewer interest)

| Surface | URL / Command | What it shows | Best for showing… |
|---|---|---|---|
| **1. CLI** | `python -m src.cli triage --account "Acme ABA Clinic"` | End-to-end read → reason → propose → confirm → write | Multi-step AI automation pillar |
| **2. HTTP API** | `POST centralreach-bot-demo.vercel.app/api/triage` | Same flow as a public web API | Productionization, integration story |
| **3. Salesforce LWC** | "Triage with AI" button on any Account record | Native-Salesforce surface, Apex callout to bot, LWC renders results | Full-stack SFDC integration pillar |
| **4. Tool-use chatbot** | `mikecutillo.vercel.app/chat` | Anthropic tool-use loop choosing between 4 tools | Tool-use literacy, conversational AI literacy |
| **5. Dashboard** | `mikecutillo.vercel.app/dashboard.html` | Plotly viz of all bot outputs across 30 accounts; same data also bundled as a portable Tableau `.twbx` committed to the public repo | Tableau / BI / RevOps pillar |

---

## The demo flow (3 minutes, screen share)

Order of tabs to have open:
1. Terminal at `~/Documents/centralreach-bot-demo/`
2. Your Salesforce org's Accounts tab (filtered to the demo accounts)
3. GitHub repo at github.com/mikecutillo/centralreach-bot-demo

Steps:

| Time | What you do | What they see |
|---|---|---|
| 0:00-0:15 | Type `python -m src.cli triage --account "Acme ABA Clinic"` | CLI prompt |
| 0:15-0:35 | Terminal prints the ontology tree | "Account, 3 Contacts, 1 Opp, 3 Activities" |
| 0:35-1:30 | Bot prints reasoning panel | RISK level, confidence, cited reasons, suggested next step |
| 1:30-1:45 | Bot asks "Execute? [y/n]", you type `y` | Task ID + Opp update ID printed |
| 1:45-2:15 | Switch to Salesforce tab, refresh Acme Opp | New Activity logged, Opp Probability updated |
| 2:15-2:45 | Switch back to terminal, run `python tests/test_eval.py` | RAGAS-shaped scorecard prints |
| 2:45-3:00 | "And the code is here: github.com/mikecutillo/centralreach-bot-demo" | Public repo |

**Backup if anything breaks:** "Let me show you the recording — my home network's been flaky."

---

## STAR stories — one per JD pillar

### Pillar 1: Multi-step AI automation across systems

**Situation:** I needed to build something that could read from a structured system, reason with an LLM, propose actions, and write back — with safety rails.

**Task:** Build it in 3 days against the CentralReach JD.

**Action:** Designed a CLI that walks an Account → Contacts → Opportunities → Activities graph, builds an ontology-shaped prompt, calls Claude for structured JSON output, validates against Pydantic schemas (rejects empty reasoning, bad stage enums, missing fields), asks the human for confirmation, then executes Salesforce REST API writes.

**Result:** Working end-to-end demo (the one I'm showing you). Multi-step pipeline with state passing through typed objects, human-in-the-loop confirmation, and structured error handling.

### Pillar 2: Full-stack LLM ↔ Salesforce integration

**Situation:** Most LLM demos read CRM data into a prompt. Few actually write structured outputs BACK into the CRM.

**Task:** Make the round trip work for real Salesforce objects (Accounts, Contacts, Opportunities, Activities) with production-grade auth.

**Action:** Wrote `sfdc_client.py` as a typed wrapper over `simple-salesforce`. Used OAuth 2.0 Client Credentials Flow (not the legacy username+password+token — production auth pattern with a Connected App + Run-As user). Pulls graphs via REST, writes back Activities and updates Opportunities. Pydantic models on both ends ensure the data crossing the boundary is well-formed.

**Result:** The demo creates real Tasks and updates real Opportunity records in Salesforce in real time.

### Pillar 3: Prompt engineering + LLM evaluation

**Situation:** Without an eval framework, prompt iterations are gut-feel. The JD specifically calls for RAGAS or TruLens experience.

**Task:** Build a regression suite that catches when the model degrades or hallucinates.

**Action:** Implemented three RAGAS-shaped metrics from scratch — `faithfulness` (did the LLM cite real values vs. fabricate them?), `answer_relevance` (do at_risk flags match expectations?), and `context_precision` (did the LLM cite the right Activity IDs?). Hand-rolled vs. `pip install ragas` for control over what each metric means for our SFDC schema, and to avoid a heavyweight dep that could fail mid-demo.

**Result:** The eval suite at `tests/test_eval.py` runs 5 cases, prints a scorecard, and catches genuine issues — including one case where the LLM hallucinated a "27 day" number that wasn't in the source graph. That's not a metric failure, that's the eval doing its job.

### Pillar 4: Knowledge-based AI + ontology design

**Situation:** The naive approach to LLM + CRM is to dump flat fields into a prompt. That loses the relational structure that's actually load-bearing for reasoning.

**Task:** Get the LLM to reason about *relationships* — "this decision-maker is blocked, on this Opp, by this signal from this Activity."

**Action:** Designed a typed entity graph in `ontology.py` using Pydantic — Account-has-Contacts, Opportunity-belongs-to-Account, Activity-on-Opportunity. The prompt builder walks the graph and serializes it as a tree, not a flat field dump. The LLM sees the structure of the world, not just attributes.

**Result:** The bot's reasoning cites entity-level relationships (e.g., "Sarah Chen on Opp 006ACME-Renewal raised budget freeze concern on activity 00TACME-3, CFO Priya Patel last engaged 60 days ago"). That's relational reasoning, not attribute matching. The same Pydantic types map cleanly to OWL classes / RDF triples / SKOS concept schemes — pure RDF would be a port, not a rewrite.

### Pillar 5 (Preferred Qual): Tableau / SFDC dashboards in cross-functional analytics

**Situation:** The JD lists Tableau as a preferred qualification AND names it as a day-to-day responsibility: *"Collaborate with Tableau and Salesforce stakeholders to surface AI-driven insights through dashboards."* The reasoning surface CS teams actually look at every morning isn't a CLI or a chatbot — it's a dashboard.

**Task:** Bridge the bot's per-Opportunity structured outputs to a BI surface the CS team would use without engineering involvement.

**Action:** Built a CSV export pipeline (`scripts/export_triage_csv.py`) that runs the LLM bot across 30 hand-crafted + synthetic ABA-clinic AccountGraphs and writes a flat CSV. Then surfaced the data in two parallel dashboards: a Plotly HTML dashboard at `mikecutillo.vercel.app/dashboard.html` (deterministic, deployed) and a Tableau workbook — `scripts/package_tableau.py` bundles a portable `.twbx` (CSV-fed) that's committed to the public repo and opens in Tableau Desktop or the free Tableau Reader. Both render the same KPIs (at-risk count, revenue at risk, avg confidence), a "revenue at risk by industry" bar, a risk-level × stage heatmap, and a top-10 table with bot-cited reasons.

**Result:** The CS-team-facing surface the JD asks for — the Plotly view live and clickable at `mikecutillo.vercel.app/dashboard.html`, the Tableau workbook a real `.twbx` in the public repo anyone can open in Tableau Desktop/Reader. The talking-point line: *"Same bot output, three views — engineers run the CLI, integrators hit the LWC, leadership looks at the dashboard. Different audiences, same source of truth."*

---

## 10 anticipated technical follow-ups (with prepared answers)

### Q: How would you handle PII in prompts?
**A:** Three patterns: (1) strip identifying fields before they hit the LLM if not needed for the task — Salesforce has a notion of "encrypted fields" and "platform shield" for this; (2) for fields that ARE needed, use a stable hash as the identifier in prompts so the LLM doesn't see raw PII but can still link reasoning to specific records; (3) never log raw prompt text in long-term storage. In production I'd add a redaction layer before the LLM call and a separate audit log that only stores entity IDs + decision outcomes.

### Q: What if Claude returns malformed JSON mid-demo?
**A:** Three-tier fallback in `_parse_json_with_fallback`: direct `json.loads`, then strip markdown fences, then greedy first-`{` to last-`}` extraction. If all three fail, raise ValueError and the agent retries once with a "JSON only, no prose" reminder. In production I'd also use Anthropic's tool-use mode or OpenAI's structured outputs API which guarantee schema-conformant responses — but the parse fallback is good defensive programming regardless.

### Q: How would this scale to 10K accounts?
**A:** Three changes: (1) **batching** — don't process accounts serially; group by Account Owner and run async batches with rate limiting against the Anthropic API; (2) **caching** — embed the Account graph as a vector, store in a vector DB (Pinecone or pgvector), and skip the LLM call if the graph hasn't changed materially since last triage; (3) **prioritization** — run a cheap classifier first (rule-based or fine-tuned small model) to pick the top 10% of accounts that are MOST likely at-risk, then spend LLM cycles on those. The current per-account cost is about $0.01, so at 10K/day that's $100/day — bearable but worth optimizing.

### Q: Why Claude over GPT?
**A:** Honestly, both work. The agent has a `LLMProvider` Protocol so swapping providers is a 5-line class change. I chose Claude for this specifically because Sonnet 4.6 has reliable structured-output behavior with longer context windows, which matters when the Account graph is large. If you're an OpenAI shop or using GPT-4 for cost, the same code works.

### Q: Have you used LangChain or LlamaIndex?
**A:** Yes for prototypes. In production I tend to prefer thin wrappers — what you saw is about 300 lines of Python. The framework overhead is real and version churn is painful. For this use case the only LangChain feature I'd need is the agent loop, and that's a `while` loop with a tool-call dispatcher. For RAG over historical data, LlamaIndex's graph index is genuinely useful — I'd use it if we added retrieval over past Activities.

### Q: What's your eval gold-standard process?
**A:** Three-layer: (1) **manual gold set** — N=50 cases labeled by hand for the binary classification at minimum; (2) **regression suite** — auto-runs on PR with hand-rolled metrics like the scorecard you saw, blocks merge on regression; (3) **periodic human spot-check** — weekly review of 10 random production decisions to catch drift the auto-eval misses. The RAGAS-shaped metrics are the auto-eval layer. The manual review catches things like "the bot is technically right but tone-deaf to context."

### Q: What's your tool-use philosophy?
**A:** Default to structured outputs (more reliable, easier to test, no ambiguity about which action will fire). Graduate to tool-use when the decision space genuinely branches — when the model needs to choose between "query SFDC for more context", "write activity", "escalate to human". For triage like in the demo, structured outputs are sufficient because the flow is always read → score → propose → write. If we added a "ask SFDC for related Opps in this Industry" step, that's when tool-use earns its complexity.

### Q: RAGAS vs TruLens — preference?
**A:** RAGAS for output-quality metrics on the QA-style tasks — faithfulness, relevance, precision. TruLens for trace-level debugging when you need to see WHERE in a chain the failure happened. I'd use both: RAGAS in CI to catch quality regressions, TruLens in dev when an output is weird and I need to figure out which step lost the plot.

### Q: Tell me about your Salesforce experience specifically.
**A:** I built and deployed a Salesforce Einstein Bot at AugmentED for customer service — pricing questions, camp availability, refund triage. The refund flow was a deliberate design call: the bot did intent classification and pulled context, but the actual refund conversation routed to me. Human-in-the-loop by design, because anything involving money or contracts shouldn't be AI-autonomous. Before that, four years at iCIMS doing enterprise SFDC-shaped integrations for Fortune 500 — J&J, Merck, GM, Ford, Prudential, ADP, Broadridge, Quest. So I've got both the SFDC platform experience and the integration-pattern muscle at scale.

### Q: What's the biggest risk you see in this role?
**A:** Over-automating in a regulated care domain. ABA therapy is sensitive — clients are kids and families, providers are clinicians, payors are insurance and Medicaid. An AI making bad CRM moves could trigger compliance issues, damage provider trust, or worse. My bias is hard toward human-in-the-loop confirmation for any AI action with stakeholder-facing consequences until measurement proves the AI is calibrated. I'd want to ship the smallest possible AI surface that delivers real value, then expand the autonomy radius as eval data accumulates — not the other way around.

### Q: Have you used Shakudo or SageMaker?
**A:** Not in production yet — I've been building on the Anthropic SDK + Python directly because the projects I've shipped didn't justify a managed platform's overhead. But I'm familiar with the patterns: SageMaker for managed notebook environments, batch inference, and model deployment endpoints; Shakudo for orchestrating the ML/AI infra stack (data + training + serving) without each team rebuilding it. The agent code already abstracts the model behind an `LLMProvider` Protocol, so adopting either is a config change, not a rewrite. For this use case — read-evaluate-write against Salesforce — what matters more than the platform is the eval framework and the structured-output contract, which travel cleanly across runtime hosts. If the team picks Shakudo or SageMaker for the platform layer, I'd adopt it on day one.

### Q: How would your bot's output flow into the dashboards CS uses today?
**A:** Three paths depending on freshness need. For batch/daily: bot writes structured outputs to a warehouse table (Snowflake, BigQuery, Redshift), Tableau or Salesforce Reports point at it, refreshes on a cadence. For near-real-time: same structured output, but CDC into a streaming table — Tableau live-connection or Salesforce Real-Time Events surfaces it within seconds. For lowest-friction: bot writes Salesforce custom fields directly (the demo does this — Probability adjustment, Description append), and any existing SFDC dashboard sees the new values without a separate pipeline. The dashboard I showed you (`mikecutillo.vercel.app/dashboard`) uses the simplest version of path 1 — the bot's output is exported to CSV which the BI tool consumes. Same architectural pattern, just decoupled for the demo.

### Q: How did you make the Tableau dashboard?
**A:** Three steps. (1) `scripts/expand_fixtures.py` generates 30 AccountGraphs — the 5 hand-crafted patterns from `tests/fixtures.py` plus 25 synthetic variations seeded for reproducibility. (2) `scripts/export_triage_csv.py` runs the LLM bot across all 30 and writes `data/triage-results.csv` — one row per Opportunity with risk score, revenue at risk, primary reason, suggested next step. (3) The CSV feeds two parallel dashboards: a Plotly HTML at `dashboard.html` (deterministic, fast to ship, deployed alongside the walking deck) and a Tableau workbook — `scripts/package_tableau.py` bundles a portable `.twbx` (CSV-fed) committed to the public repo, openable in Tableau Desktop or the free Tableau Reader. Both render the same 4 viz — 3 KPIs, revenue-at-risk-by-industry bar, risk-level × stage heatmap, top-10 actionable table. Same source of truth, different surfaces.

---

## 5 questions to ASK them (use 2-3 of them)

1. **"I noticed the JD lists external LLM APIs and vector DBs but doesn't specifically call out Agentforce. Are you building BYO-AI on top of Salesforce, or did you evaluate Agentforce and decide against it for these use cases? I'd love to understand the build-vs-buy decision."**
   *Why this question wins: signals strategic thinking + you understand the landscape. (See "Will Agentforce be forced on you" answer in the consultation conversation — they're probably building custom.)*

2. **"What does the eval methodology look like internally today? Is there a metrics framework I'd plug into or build out from scratch?"**
   *Why: opens up the RAGAS/TruLens conversation. Lets you talk about your eval harness.*

3. **"How does data flow from Salesforce into the care delivery platform — is there a shared service layer, an ETL, or are the two systems mostly isolated?"**
   *Why: shows you're thinking about the full data architecture, not just SFDC in isolation.*

4. **"What would 'good at 90 days' look like in this role? What's the first thing the team would want me to ship?"**
   *Why: lets them tell you the real onboarding goal. You can frame your STAR stories accordingly.*

5. **"Is the team's current bottleneck on the AI side or the SFDC integration side? Both have very different daily rhythms."**
   *Why: smart question that gives you signal about whether they want a Salesforce specialist who knows AI, or an AI engineer who can navigate SFDC.*

---

## 30 / 60 / 90 day pitch (if asked)

- **30 days:** Ship the triage bot pattern against one real CentralReach workflow — probably churn risk or renewal triage, whichever has the most pipeline pain. Wire it up with eval suite from day one.
- **60 days:** Add RAG over historical Case notes / Activity history. Use vector search to surface similar at-risk patterns from past Accounts ("we saw this same slip pattern in Acme Q1; here's how it resolved"). Expand the ontology to care delivery entities (Patient, Session, Authorization) if those exist in your data model.
- **90 days:** Move workflow orchestration out of Python into N8N (or Airflow if you've already committed there) so non-engineers on the CS team can edit routing logic without code changes. Formalize the eval framework with auto-regression gates on every deploy.

---

## Last-mile checklist (Friday morning, 90 min before the call)

- [ ] `cd ~/Documents/centralreach-bot-demo && source .venv/bin/activate`
- [ ] Run `python demo/smoke_test_llm.py` once to make sure it's responsive
- [ ] Run `python -m src.cli triage --account "Acme ABA Clinic" --dry-run` against real SFDC
- [ ] Have GitHub repo loaded in tab 3
- [ ] Test screen share resolution
- [ ] Coffee. Go.
