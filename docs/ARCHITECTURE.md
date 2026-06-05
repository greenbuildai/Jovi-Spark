# Spark — Architecture

## Thesis
Not "another Notion." Spark is a **cross-domain agent layer** whose moat is *trusted
context* — memory, permissions, prioritization, and a user model — over a sovereign
workspace. The canvas is commodity; the orchestration and the user model are not.

## Runtime shape

```
Browser SPA (spark/web)
        │  REST/JSON
        ▼
FastAPI (spark/api/app.py)
        │
        ├── orchestrator (spark/core/orchestrator.py)
        │       state-graph engine (spark/core/graph.py)   ── LangGraph-compatible
        │         load_profile → global_context → watchlists → workspace
        │              → finance → health → routines → compose → persist
        │
        ├── agents (spark/agents/*)          one function per graph node
        ├── connectors (spark/connectors/*)  external data, graceful w/o keys
        ├── personalization (questionnaires, user model, relevance)
        ├── finance (deterministic calculators)
        ├── compliance (guardrails + privacy)
        └── database (sovereign SQLite store)
```

## Why a custom state-graph engine
The brief calls for a durable agent runtime (LangGraph / Temporal). To keep the
prototype installable on a stock Python with **no heavy deps**, `spark/core/graph.py`
implements the same `StateGraph` surface (`add_node` / `add_edge` /
`add_conditional_edges` / `set_entry_point` / `set_interrupt_before` / `compile` /
`invoke`) plus:

* per-node error isolation (a failing agent never kills the briefing),
* a recorded execution trace (transparency), and
* `interrupt_before` hooks for human-in-the-loop.

Nodes are plain `state -> partial_state` callables, so swapping in real LangGraph or
wrapping the graph in a Temporal Schedule is a drop-in change.

## The LLM layer (`spark/core/llm.py`)
Primary: OpenAI **Responses API** (the brief's recommended runtime for new agents,
since Assistants sunsets 2026-08-26). Supports text, JSON-mode, and image input for
the food-photo / receipt agents. Fallback: a deterministic synthesiser so the system
produces coherent output with no key and no network. Callers never branch on
availability — they call `get_llm()`.

## Graceful degradation
Every connector returns a `Feed{items, live, note}`. With a key → real provider and
`live=True`; without → clearly flagged sample data and `live=False`. The UI surfaces
this honestly (live vs. sample pills). This is what makes the prototype demoable on
day one and progressively "light up" as keys are added.

## Data model (sovereign SQLite)
`users, consents, profile_traits, watchlist_items, tasks, transactions, holdings,
health_logs, briefings, approvals, audit_log`. See `spark/database/db.py`. Local-first
by design for the data-localisation / minimisation posture.

## Extending
* **New data source** → add a connector returning a `Feed`; wire it into the relevant
  agent.
* **New agent** → add `state -> partial_state` node; register it in
  `orchestrator.build_graph()`.
* **Real calendar/email send** → implement provider call inside the approval-resolution
  path in `app.py` (currently simulated after approval).
* **Real LangGraph / Temporal** → replace `spark/core/graph.py` import; node signatures
  are already compatible.
