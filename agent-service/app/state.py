"""Shared LangGraph state: each agent reads it and adds its own results."""
from __future__ import annotations

from typing import Any, TypedDict


class OnboardingState(TypedDict, total=False):
    run_id: str
    source_id: str
    source_name: str
    source_type: str          # FILE or API
    file_path: str
    attempt: int

    schema: dict              # filled by Schema Agent (detected schema + description)
    profile: dict             # filled by Schema Agent (column statistics)
    quality: dict             # filled by Quality Agent
    readiness: dict           # filled by Readiness Agent
    artifacts: list           # filled by Preparation Agent

    agent_results: list       # one entry per agent: name, status, duration_ms, output summary
    errors: list              # errors collected
    status: str               # RUNNING, DONE, FAILED
    trace_id: str | None
    trace_url: str | None


def new_state(run_id: str, source_id: str, file_path: str, source_name: str | None = None,
              source_type: str = "FILE", attempt: int = 1) -> OnboardingState:
    return OnboardingState(
        run_id=str(run_id),
        source_id=str(source_id),
        source_name=source_name or file_path.replace("\\", "/").rsplit("/", 1)[-1],
        source_type=source_type,
        file_path=file_path,
        attempt=attempt,
        schema={},
        profile={},
        quality={},
        readiness={},
        artifacts=[],
        agent_results=[],
        errors=[],
        status="RUNNING",
        trace_id=None,
        trace_url=None,
    )


def public_result(state: dict[str, Any]) -> dict[str, Any]:
    """The part of the state sent back to Spring Boot / returned by the Agent API."""
    keys = ("run_id", "source_id", "source_name", "status", "schema", "profile", "quality", "readiness",
            "artifacts", "agent_results", "errors", "trace_id", "trace_url", "attempt")
    return {k: state.get(k) for k in keys}
