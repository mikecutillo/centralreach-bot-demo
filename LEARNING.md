# LEARNING.md — how this thing works, end-to-end

This doc is for reverse-engineering. Read it once, then go open the files.

The bot has three layers, plus a fourth deployment layer:

```
┌────────────────────────────────────────────────────────────────┐
│  LAYER 1 — Ontology (the "knowledge-based AI" layer)           │
│  src/ontology.py                                               │
│  Pydantic models for Account, Contact, Opportunity, Activity   │
│  Plus AccountGraph (walked tree) + RiskScore (signal pattern)  │
└────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────────┐
│  LAYER 2 — Salesforce read/write                               │
│  src/sfdc_client.py                                            │
│  OAuth 2.0 Client Credentials Flow → access token              │
│  simple-salesforce wraps the REST API                          │
│  read_account_graph(name) → AccountGraph                       │
│  write_activity(opp_id, ...) → Task                            │
└────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────────┐
│  LAYER 3 — LLM reasoning                                       │
│  src/prompts.py + src/llm_agent.py                             │
│  Walk the AccountGraph into a tree-shaped prompt               │
│  Send to Claude (claude-sonnet-4-6)                            │
│  Parse JSON with 3-tier fallback (markdown fences, etc.)       │
│  Validate against Pydantic schema (rejects empty reasons[])    │
│  Compute revenue_at_risk post-LLM (deterministic, not from AI) │
└────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────────┐
│  LAYER 4 — Entry points (4 production surfaces + eval)         │
│  src/cli.py                              CLI for engineers     │
│  api/triage.py                           Vercel HTTP endpoint  │
│  salesforce/...                          LWC + Apex on Account │
│  mikecutillo.vercel.app/chat             Tool-use chatbot      │
│  tests/test_eval.py                      Eval harness          │
└────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌────────────────────────────────────────────────────────────────┐
│  LAYER 5 — Analytics surface (the dashboards line of the JD)   │
│  scripts/expand_fixtures.py    30 AccountGraphs (5 real + 25)  │
│  scripts/export_triage_csv.py  runs bot, writes CSV            │
│  data/triage-results.csv       35 Opp rows, ready for any BI   │
│  scripts/build_dashboard.py    renders Plotly HTML + JSON      │
│  mikecutillo.vercel.app/dashboard   Plotly dashboard (live)    │
│  tableau/CentralReach-Triage-Dashboard.twbx  in repo (Reader)  │
└────────────────────────────────────────────────────────────────┘
```

---

## Layer 1: Ontology (src/ontology.py)

### What's an "ontology" in this context?

Plain English: it's a typed map of entities + relationships that the LLM reasons over.

Naive prompt approach (what most people do):
```
Account: Acme Corp
Stage: Negotiation
Amount: $50,000
Notes: Sarah said budget freeze
```

This is a "bag of facts." The LLM has to figure out the relationships itself.

Ontology approach (what this bot does):
```
ENTITY: Opportunity[Q3 Renewal]
├── BELONGS_TO: Account[Acme Corp] (Healthcare)
├── PRIMARY_CONTACT: Contact[Sarah Chen] (Director of Operations, role=decision_maker)
├── ACTIVITIES (3):
│   ├── 2026-03-07 Call: Initial discovery
│   ├── 2026-03-29 Email: Proposal sent
│   └── 2026-04-20 Email: BUDGET FREEZE RAISED (last contact)
├── DAYS_IN_STAGE: 47 (segment avg: 18)
└── STAGE: Negotiation
```

The structure IS the ontology. The LLM doesn't have to discover that Sarah is connected to the Opp via an Activity — that's wired by the data model.

### Why Pydantic and not formal RDF/OWL?

Pydantic gives you typed Python classes with validation, IDE autocomplete, and JSON serialization out of the box. RDF/OWL gives you formal reasoners and SPARQL queries. For Salesforce automation, Pydantic's enough. For semantic web work, you'd want RDF.

The concepts map cleanly:
- Pydantic class = OWL class
- Pydantic Field with relationship = OWL object property  
- Literal[...] enum = SKOS concept scheme

### Key files

- `Account, Contact, Opportunity, Activity` — leaf entities, mirror SFDC objects
- `AccountGraph` — walked tree containing one Account + its related entities. THIS is the data structure that gets serialized into the prompt.
- `RiskScore` — the LLM's structured output. Pydantic enforces `reasons: list[str] = Field(min_length=1)` — the model literally cannot return an at-risk flag without explaining why
- `ProposedWrite` — a proposed Salesforce write the LLM wants to make. Never auto-executed; needs human confirmation
- `TriageDecision` — the full bot output: list of RiskScores + list of ProposedWrites

---

## Layer 2: Salesforce client (src/sfdc_client.py)

### How OAuth 2.0 Client Credentials Flow works

```
1. Bot has Consumer Key + Consumer Secret (from External Client App in SFDC)
2. POST https://[mydomain]/services/oauth2/token
   body: { grant_type: 'client_credentials', client_id: ..., client_secret: ... }
3. Salesforce returns: { access_token: 'XXX', instance_url: 'https://...' }
4. Bot uses access_token as Bearer for all subsequent REST API calls
5. Token expires; bot will re-exchange when it does (currently not handled — for prod, add refresh)
```

The "Run-As" user we set in the External Client App is whose permissions the token assumes. So when the bot queries SFDC, it's effectively logged in as Mike's user.

### Why Client Credentials instead of username/password+token

Agentforce trial orgs disable the legacy SOAP login by default (it's deprecated). Client Credentials Flow is the modern server-to-server pattern. Side benefit: matches what you'd use in production.

### The read_account_graph function

This walks Salesforce REST API in 4 queries:
1. SELECT Account WHERE Name = ... (one Account)
2. SELECT Contact WHERE AccountId = ... (its Contacts)
3. SELECT Opportunity WHERE AccountId = ... (its Opps)
4. SELECT Task WHERE AccountId = ... AND ActivityDate >= 90 days ago (recent Activities)

Then assembles them into an AccountGraph. That's the ontology made concrete from live SFDC data.

---

## Layer 3: LLM reasoning (src/prompts.py + src/llm_agent.py)

### The system prompt

`src/prompts.py:SYSTEM_PROMPT` does four things:
1. Teaches Claude what an Account graph looks like (the ontology)
2. Tells Claude what JSON shape to return
3. Lists 5 hard rules (no flagging Closed Opps, no fabricating numbers, etc.)
4. Wraps in a structured-output contract

`FEW_SHOT_SYSTEM_PROMPT` extends it with 2 worked example I/O pairs. The CLI has `--mode few-shot` to switch.

### The user prompt (build_triage_prompt)

This walks the AccountGraph as a tree:
```python
## Account
- id: 001g5...
- name: Acme ABA Clinic
- industry: Healthcare

## Contacts (3)
- 003g5... | Sarah Chen | Director of Operations | last_touched=2026-04-20
- ...

## Opportunities (2)
- 006g5... | Q3 Renewal | stage=Negotiation | days_in_stage=47 | probability=60%
- ...

## Recent Activities (6)
- 2026-04-20 | Email: Budget freeze concern raised — no response since
- ...
```

The TREE STRUCTURE is what makes this "ontology-shaped" instead of a flat field dump. Claude sees that the Budget Freeze activity is on the Q3 Renewal Opp, owned by Sarah, etc. Relationships are first-class.

### JSON parse fallback (3 tiers)

LLMs sometimes wrap their JSON in markdown fences (```json ... ```) or include prose around it. The parser tries:

1. **Direct `json.loads()`** — happy path
2. **Strip markdown fences** — regex `r"```(?:json)?\s*(\{.*\})\s*```"` 
3. **Greedy {...} extraction** — `text.find("{")` to `text.rfind("}")`

If all three fail, raises ValueError. Production code would retry with "JSON only" reminder.

### Pydantic validation = the safety rail

After parsing, every RiskScore goes through `RiskScore(**dict)` which:
- Rejects empty `reasons[]` (the `min_length=1` constraint)
- Rejects invalid `risk_level` enum values
- Coerces types (string `"0.78"` → float `0.78`)
- Raises ValidationError if anything's malformed

This is what turns "trust the LLM blob" into "validate at the boundary."

### revenue_at_risk — computed, not LLM-supplied

```python
revenue_at_risk = opp.amount * (1 - opp.probability/100) * risk_weight
```

The bot post-processes this AFTER the LLM returns. We don't let the LLM hallucinate a dollar figure — it's deterministic from the Opp's data + the LLM's qualitative risk_level. This pattern (LLM for qualitative, code for quantitative) is the right division of labor.

---

## Layer 4: Entry points

### CLI (src/cli.py)

Typer-based. Two commands:
- `list-accounts` — browse SFDC
- `triage --account NAME` — run the full flow with human y/n confirmation

Flags: `--dry-run` (no writes), `--auto` (skip confirmation), `--mode few-shot` (use few-shot prompt).

### Vercel endpoint (api/triage.py)

Same code, different entry point. It's a Python serverless function:
- Vercel reads `vercel.json` to know it's Python
- The class must be named `handler` and inherit from `BaseHTTPRequestHandler`
- Vercel handles request routing + env vars + cold-start
- Cold start adds ~10-15s; warm calls are fast

URL: `https://centralreach-bot-demo.vercel.app/api/triage`

### Salesforce LWC + Apex (salesforce/)

Why this exists: Salesforce blocks Lightning Web Components from making direct HTTP calls to external domains (CSP). The standard pattern is:

```
LWC (browser, in Salesforce UI)
  ↓ calls @AuraEnabled
Apex class (server, in Salesforce)
  ↓ Http.send() to whitelisted URL
Remote Site Setting (whitelist) ← required
  ↓
External URL (centralreach-bot-demo.vercel.app)
```

Three metadata pieces:
- `classes/TriageBotCallout.cls` — Apex class with `@AuraEnabled` method that calls the Vercel endpoint
- `lwc/triageButton/` — Lightning Web Component (HTML + JS + meta XML) that imports the Apex method and renders the result
- `remoteSiteSettings/VercelTriageBot.remoteSite-meta.xml` — whitelists the Vercel domain so Apex callouts are allowed

Deploy with: `sf project deploy start --target-org centralreach` (from the `salesforce/` directory).

Activate by adding the LWC to an Account Lightning Record Page via Lightning App Builder.

### Tool-use chatbot (walking-deck-v2/api/triage-chat.mjs + chat.html)

The fourth production surface. Lives at `mikecutillo.vercel.app/chat`. Conversational interface backed by an Anthropic tool-use loop with 4 tools:

- `list_at_risk_opps` — pulls the at-risk slice from triage-results.json
- `read_account_graph` — fuzzy-matches an Account by name from fixtures-mirror.json
- `run_triage` — returns the pre-computed TriageDecision for an Account
- `show_dashboard` — returns the dashboard URLs

The loop runs at most 5 iterations. Each tool call gets a visible "🔧 used tool X" badge in the UI, so the interviewer can see the bot's decision process. Pre-computed data (no live SFDC dependency) keeps latency low and the demo robust against network/auth glitches.

Why this surface adds something the other 3 don't:
- CLI / HTTP / LWC all use **structured output** (one shot, return JSON).
- /chat uses **tool-use** (model decides which function to call, then synthesizes from the result).
- Talking point: "tool-use is the right pattern when the decision space genuinely branches — structured outputs are right when the flow is always the same. I shipped both so I can speak to the tradeoff."

### Analytics surface (scripts/* + dashboard.html)

The fifth surface — bridging structured outputs into a BI tool, which the JD names explicitly as a day-to-day responsibility.

The pipeline: `expand_fixtures.py` generates 30 AccountGraphs (5 hand-crafted + 25 synthetic, deterministic seed). `export_triage_csv.py` runs the TriageAgent across all 30 and writes a flat CSV. `build_dashboard.py` reads the CSV and outputs (a) `walking-deck-v2/api/triage-results.json` for the chat backend and (b) `walking-deck-v2/dashboard.html` — a self-contained Plotly dashboard with 3 KPIs, a revenue-at-risk bar by industry, a risk-level × stage heatmap, and a top-10 actionable table.

Same CSV can feed Tableau, looker.studio, Hex, or any BI tool — the bot's job is to produce structured data; the BI layer is the surface humans look at.

### Eval harness (src/eval.py + tests/test_eval.py)

Three RAGAS-shaped metrics, hand-rolled (not via `pip install ragas` — wanted control + reliability):

1. **Faithfulness** — for each numeric indicator the LLM cited (`days_in_stage=47`), is that value actually in the source AccountGraph? Penalty for hallucinated numbers.
2. **Answer relevance** — does each at-risk flag match the expected fixture? Match the "should this be flagged" expectation.
3. **Context precision** — did the LLM cite the right Activity IDs in its reasoning, and use the right keywords?

5 fixtures (Acme/Beacon/Cedar/Foothills/Daybreak) exercise different patterns. Run with `python tests/test_eval.py`.

---

## How to extend

### Add a new entity type
1. Define the Pydantic class in `src/ontology.py`
2. Add it to `AccountGraph` as a list
3. Add the SFDC query in `src/sfdc_client.py:read_account_graph`
4. Update `src/prompts.py:build_triage_prompt` to serialize it into the prompt

### Add a new bot decision type
1. Update `ProposedWrite.action` Literal to include the new action
2. Add handling in `src/cli.py:_execute_write` (for CLI) and `api/triage.py:_do_triage` (for API)
3. Update the system prompt to teach Claude when to propose the new action

### Add a new eval metric
1. Implement the metric function in `src/eval.py`
2. Add a column in the scorecard table in `tests/test_eval.py:print_scorecard`
3. Update test cases in `tests/test_cases.yaml` to include expected values for the new metric

### Swap LLM providers
1. Implement a new class in `src/llm_agent.py` that matches the `LLMProvider` Protocol (one method: `complete(system, user, max_tokens) -> str`)
2. Pass it to `TriageAgent(provider=YourProvider())`
3. The rest of the code is unchanged.

---

## What I'd change in production

- Add token refresh for the Salesforce OAuth flow (currently no retry on expiration)
- Add rate limiting on the Vercel endpoint (currently unlimited)
- Move secrets to a proper vault (Doppler, AWS Secrets Manager) instead of Vercel env vars
- Add a vector DB layer for RAG over historical Activities (Pinecone or FAISS)
- Move workflow orchestration into N8N or Airflow so non-engineers can edit triggers
- Add structured logging + observability (Datadog, Honeycomb)
- Add a retry-with-jitter wrapper around the Claude API call
- Add request IDs that flow all the way through (LWC → Apex → Python → Claude → response)
- Build a proper test suite with mocked SFDC + mocked Claude

---

*Built May 13-14, 2026, for the CentralReach AI Automation & CRM Integration Engineer interview. — Mike Cutillo*
