"""Specialist agents. Each exposes graph-node callables: ``state -> partial state``.

These are deliberately plain functions so the orchestration engine (our
LangGraph-compatible runtime, or real LangGraph) can wire them up identically.
"""
from . import (  # noqa: F401
    briefing_agent,
    workspace_agent,
    watchlist_agent,
    finance_agent,
    health_agent,
    routine_agent,
    image_intake_agent,
)
