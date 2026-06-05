# Spark — Agentic Daily Briefing & Personal Operating System

A **self-hosted, cross-domain agent layer** that learns what you care about, watches the
outside world for changes, turns images into structured logs, and writes decisions back
into your day — with human approval on anything that sends, spends, or schedules.

This is a **production-ready prototype**, not a toy. It is built around the product thesis
from the strategy brief: *a personalized operating system for work and life, with three
briefing layers every day* —

1. **Global context** — world, business, markets.
2. **Enabled watchlists** — topics, competitors, target employers, holdings, launches.
3. **Personal action** — calendar, tasks, spending, health, routines.

The defensible part is the **memory, permissions, prioritization logic, and user model** —
not the canvas. So Spark ships its own sovereign workspace (no Notion, no third-party SaaS
required to run).

---

## What is actually built here

| Layer | Module | Status |
|-------|--------|--------|
| Sovereign store (DPDP-friendly local SQLite) | `spark/database` | ✅ working |
| LangGraph-style durable orchestrator | `spark/core/orchestrator.py` | ✅ working |
| LLM abstraction (OpenAI Responses API + offline fallback) | `spark/core/llm.py` | ✅ working |
| Briefing agent (3-layer daily artifact) | `spark/agents/briefing_agent.py` | ✅ working |
| Workspace agent (tasks / deadlines / "what matters today") | `spark/agents/workspace_agent.py` | ✅ working |
| Watchlist agent (competitors / employers / jobs / launches) | `spark/agents/watchlist_agent.py` | ✅ working |
| Finance planner (SIP / SWP / bond yield / projections) | `spark/agents/finance_agent.py` + `spark/finance` | ✅ working |
| Health agent (food-photo → nutrition, USDA-grounded) | `spark/agents/health_agent.py` | ✅ working |
| Routine coach (focus blocks from energy + load) | `spark/agents/routine_agent.py` | ✅ working |
| Image-intake agent (receipt + meal OCR, provider-abstracted) | `spark/agents/image_intake_agent.py` | ✅ working |
| Personalization (TIPI / WHO-5 / MEQ / risk tolerance) | `spark/personalization` | ✅ working |
| Compliance (consent, audit, right-to-erasure, guardrails) | `spark/compliance` | ✅ working |
| Data connectors (News, GDELT, markets, jobs, ProductHunt, USDA) | `spark/connectors` | ✅ working (graceful w/o keys) |
| REST API | `spark/api` | ✅ working |
| Single-page dashboard (no build step) | `spark/web` | ✅ working |

**Graceful degradation is a first-class feature.** Every external integration checks for its
key at runtime. With a key it calls the real provider; without one it returns clearly
flagged *sample* data so the dashboard is never empty and the prototype is always demoable.

---

## Quick start (Windows / PowerShell)

```powershell
cd "E:\Company\Green Build AI\R&D\Jovi-spark"

python -m venv venv
venv\Scripts\Activate.ps1

pip install -r requirements.txt

# optional but recommended — copy and fill in any keys you have
copy .env.example .env

python run.py
```

Then open **http://127.0.0.1:8000** in your browser.

> No keys? It still runs. You'll see sample briefings labelled `sample` and a banner
> telling you which integrations are live vs. simulated.

### macOS / Linux

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

---

## How a day flows

```
            ┌──────────────────────────────────────────────────────────┐
            │                    DAILY ORCHESTRATION                    │
            │  (durable state graph — spark/core/orchestrator.py)       │
            └──────────────────────────────────────────────────────────┘
   load_profile ─▶ global_context ─▶ watchlists ─▶ workspace ─▶ finance
        │                                                          │
        └────────────▶ health ─▶ routines ─▶ compose ─▶ persist ───┘
                                                 │
                                    one "daily object" written to the
                                    sovereign store + surfaced in the UI
                                    (email / calendar writes are gated
                                     behind explicit human approval)
```

## Safety posture (built in, not bolted on)

- **Finance** defaults to *planning, education, and scenario analysis*. Active trading is a
  separate, explicitly high-risk bucket. Every finance output carries a non-advice
  disclaimer (`spark/compliance/guardrails.py`).
- **Health** outputs always show confidence and keep portions/ingredients editable. The
  agent supports awareness, never diagnosis.
- **Privacy** is architectural: consent is recorded per data category, every sensitive
  read/write is appended to an audit log, and there is a real **right-to-erasure** endpoint
  that purges a category and logs the purge.
- **Approval gates** wrap anything outward-facing (send email, change calendar, high-stakes
  finance/health advice).

See `docs/ARCHITECTURE.md` for the full design and `docs/COMPLIANCE.md` for the privacy model.

---

## Project layout

```
spark/
  config.py              # env-driven settings, key detection
  database/              # sovereign SQLite store + repositories
  core/                  # orchestrator, shared state, LLM abstraction
  agents/                # the seven specialist agents
  connectors/            # external data providers (graceful w/o keys)
  personalization/       # questionnaires + user model + relevance scoring
  finance/               # SIP / SWP / bond / projection calculators
  compliance/            # consent, audit, erasure, guardrails
  api/                   # FastAPI app + routers
  web/                   # single-page dashboard (vanilla, no build step)
run.py                   # entrypoint
```
