"""A tiny, dependency-free state-graph engine that mirrors LangGraph's API.

The strategy brief calls for a *durable agent runtime* (LangGraph / Temporal).
For a prototype that must run on a stock Python with no heavy installs, we ship
this compatible engine: the same ``StateGraph`` / ``add_node`` / ``add_edge`` /
``set_entry_point`` / ``compile`` / ``invoke`` surface, plus:

  * **conditional edges** (router functions),
  * **per-node error isolation** — one failing agent never kills the briefing,
  * **a recorded execution trace** for transparency, and
  * **human-in-the-loop hooks** via ``interrupt_before`` nodes that park an
    approval instead of executing.

Swapping in real LangGraph later is a drop-in: nodes are plain
``state -> partial_state`` callables.
"""
from __future__ import annotations

import time
import traceback
from typing import Any, Callable, Dict, List, Optional

END = "__end__"

Node = Callable[[Dict[str, Any]], Dict[str, Any]]
Router = Callable[[Dict[str, Any]], str]


class CompiledGraph:
    def __init__(
        self,
        nodes: Dict[str, Node],
        edges: Dict[str, str],
        conditional: Dict[str, Router],
        entry: str,
        interrupt_before: set[str],
    ) -> None:
        self._nodes = nodes
        self._edges = edges
        self._conditional = conditional
        self._entry = entry
        self._interrupt_before = interrupt_before

    def invoke(self, state: Dict[str, Any], max_steps: int = 100) -> Dict[str, Any]:
        current = self._entry
        steps = 0
        state.setdefault("log", [])
        while current and current != END and steps < max_steps:
            steps += 1
            if current in self._interrupt_before:
                state["log"].append(f"⏸ interrupt before '{current}' (awaiting approval)")
                # Park: do not execute; downstream consumer handles the approval queue.
                break
            node = self._nodes.get(current)
            if node is None:
                state["log"].append(f"✗ unknown node '{current}', stopping")
                break
            started = time.perf_counter()
            try:
                update = node(state) or {}
                # shallow-merge the returned partial state
                for key, value in update.items():
                    if key == "log" and isinstance(value, list):
                        state["log"].extend(value)
                    elif (
                        key in state
                        and isinstance(state[key], list)
                        and isinstance(value, list)
                    ):
                        state[key].extend(value)
                    else:
                        state[key] = value
                ms = (time.perf_counter() - started) * 1000
                state["log"].append(f"✓ {current} ({ms:.0f} ms)")
            except Exception as exc:  # isolate node failure
                ms = (time.perf_counter() - started) * 1000
                state["log"].append(f"✗ {current} failed after {ms:.0f} ms: {exc}")
                state.setdefault("_errors", []).append(
                    {"node": current, "error": str(exc), "trace": traceback.format_exc()}
                )
            current = self._next(current, state)
        return state

    def _next(self, current: str, state: Dict[str, Any]) -> Optional[str]:
        if current in self._conditional:
            return self._conditional[current](state)
        return self._edges.get(current, END)


class StateGraph:
    """LangGraph-compatible builder."""

    def __init__(self, state_schema: type | None = None) -> None:
        self._nodes: Dict[str, Node] = {}
        self._edges: Dict[str, str] = {}
        self._conditional: Dict[str, Router] = {}
        self._entry: str = ""
        self._interrupt_before: set[str] = set()

    def add_node(self, name: str, fn: Node) -> "StateGraph":
        self._nodes[name] = fn
        return self

    def add_edge(self, src: str, dst: str) -> "StateGraph":
        self._edges[src] = dst
        return self

    def add_conditional_edges(self, src: str, router: Router) -> "StateGraph":
        self._conditional[src] = router
        return self

    def set_entry_point(self, name: str) -> "StateGraph":
        self._entry = name
        return self

    def set_interrupt_before(self, *names: str) -> "StateGraph":
        self._interrupt_before.update(names)
        return self

    def compile(self) -> CompiledGraph:
        if not self._entry:
            raise ValueError("StateGraph has no entry point")
        return CompiledGraph(
            self._nodes,
            self._edges,
            self._conditional,
            self._entry,
            self._interrupt_before,
        )
