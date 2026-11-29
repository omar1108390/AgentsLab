"""LangGraph orchestrator: Schema -> Quality -> Readiness -> Preparation.

Each agent node is wrapped so that it:
  - publishes AGENT_STARTED / AGENT_FINISHED / AGENT_FAILED events
  - is recorded as an "agent" span in the Langfuse trace
  - records its duration and output in `agent_results`
  - on a permanent error, routes the graph to the error handler (run FAILED);
    on a TransientError, re-raises so the Celery task can retry the whole run.
"""
from __future__ import annotations

import time
import traceback
from typing import Any

from langgraph.graph import END, START, StateGraph

from . import tracing
from .agents import PIPELINE
from .events import EventPublisher
from .mcp_client import TransientError
from .state import OnboardingState


def _summary(name: str, out: dict[str, Any]) -> Any:
    """What is stored as the agent's output (AGENT_RESULT.output)."""
    if name == "preparation":
        return [{k: a[k] for k in ("type", "file_name", "size_bytes")} for a in out.get("artifacts", [])]
    return out.get(name)


def _make_node(agent, publisher: EventPublisher):
    name = agent.NAME

    async def node(state: OnboardingState) -> dict[str, Any]:
        publisher.publish("AGENT_STARTED", agent=name)
        start = time.perf_counter()
        try:
            with tracing.span(f"{name}-agent", as_type="agent", input={"file_path": state["file_path"]}) as obs:
                out = await agent.run(state)
                tracing.update_observation(obs, output=_summary(name, out))
        except TransientError as exc:
            publisher.publish("AGENT_FAILED", agent=name, error=str(exc), retryable=True,
                              duration_ms=int((time.perf_counter() - start) * 1000))
            raise
        except Exception as exc:
            duration = int((time.perf_counter() - start) * 1000)
            publisher.publish("AGENT_FAILED", agent=name, error=str(exc), duration_ms=duration)
            return {
                "status": "FAILED",
                "errors": state.get("errors", []) + [{
                    "agent": name, "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(limit=5),
                }],
                "agent_results": state.get("agent_results", []) + [
                    {"agent_name": name, "status": "FAILED", "duration_ms": duration, "output": None,
                     "error": str(exc)}
                ],
            }
        duration = int((time.perf_counter() - start) * 1000)
        tool_calls = out.pop("_tool_calls", [])
        out.pop("_text_source", None)
        publisher.publish("AGENT_FINISHED", agent=name, duration_ms=duration, tool_calls=len(tool_calls))
        out["agent_results"] = state.get("agent_results", []) + [
            {"agent_name": name, "status": "DONE", "duration_ms": duration,
             "tool_calls": tool_calls, "output": _summary(name, out)}
        ]
        return out

    return node


async def _error_handler(state: OnboardingState) -> dict[str, Any]:
    return {"status": "FAILED"}


async def _finish(state: OnboardingState) -> dict[str, Any]:
    return {"status": "DONE"}


def build_graph(publisher: EventPublisher):
    graph = StateGraph(OnboardingState)
    names = [a.NAME for a in PIPELINE]
    for agent in PIPELINE:
        graph.add_node(agent.NAME, _make_node(agent, publisher))
    graph.add_node("error_handler", _error_handler)
    graph.add_node("finish", _finish)

    graph.add_edge(START, names[0])
    for i, name in enumerate(names):
        nxt = names[i + 1] if i + 1 < len(names) else "finish"
        graph.add_conditional_edges(
            name,
            lambda s, nxt=nxt: "error_handler" if s.get("status") == "FAILED" else nxt,
            [nxt, "error_handler"],
        )
    graph.add_edge("error_handler", END)
    graph.add_edge("finish", END)
    return graph.compile()


@tracing.traced("onboarding-run", as_type="chain")
async def _traced_run(state: OnboardingState, publisher: EventPublisher) -> OnboardingState:
    trace_id, trace_url = tracing.current_trace()
    state = {**state, "trace_id": trace_id, "trace_url": trace_url}
    with tracing.trace_attributes(
        trace_name=f"run {state['run_id']} / {state['source_name']}",
        session_id=f"source-{state['source_id']}",
        tags=["dataonboard", state.get("source_type", "FILE").lower()],
        metadata={"run_id": str(state["run_id"]), "source_id": str(state["source_id"]),
                  "attempt": str(state.get("attempt", 1))},
    ):
        tracing.update_current(input={"file_path": state["file_path"], "source_name": state["source_name"]})
        final = await build_graph(publisher).ainvoke(state)
        tracing.update_current(
            output={"status": final.get("status"),
                    "readiness_score": (final.get("readiness") or {}).get("readiness_score")},
            level="ERROR" if final.get("status") == "FAILED" else "DEFAULT",
        )
    return final


async def run_pipeline(state: OnboardingState, publisher: EventPublisher) -> OnboardingState:
    """Run the four agents. Raises TransientError (for retry); other errors end in status FAILED."""
    try:
        return await _traced_run(state, publisher)
    finally:
        tracing.flush()
