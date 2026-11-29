"""FastAPI Agent API (internal, called by Spring Boot). Swagger UI: http://localhost:8000/docs

POST /agents/run only *enqueues* the job and answers 202 immediately; a Celery worker runs it.
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from . import config, llm, tracing
from .events import EventPublisher, redis_client, run_key, save_run_fields
from .orchestrator import run_pipeline
from .state import new_state, public_result

app = FastAPI(
    title="DataOnboard AI - Agent API",
    version="1.0.0",
    description="Queues multi-agent analyses of data sources and reports their status, results and logs.",
)


class RunRequest(BaseModel):
    run_id: str | None = Field(None, description="Run id created by Spring Boot. Generated if omitted.")
    source_id: str = Field(..., description="Data source id")
    file_path: str = Field(..., description="Local path or s3://bucket/key of the dataset")
    source_name: str | None = Field(None, description="Display name (default: file name)")
    source_type: Literal["FILE", "API"] = "FILE"

    model_config = {"json_schema_extra": {"example": {
        "run_id": "17", "source_id": "42", "file_path": "s3://dataonboard/sources/42/transactions.csv",
        "source_name": "transactions.csv", "source_type": "FILE"}}}


class RunAccepted(BaseModel):
    run_id: str
    celery_task_id: str
    status: str = "QUEUED"


def _redis_or_503():
    r = redis_client()
    if r is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Redis is not reachable: cannot queue the job")
    return r


@app.post("/agents/run", status_code=status.HTTP_202_ACCEPTED, response_model=RunAccepted, tags=["runs"])
def enqueue_run(req: RunRequest) -> RunAccepted:
    """Queue an analysis. Returns at once; follow progress with the events or GET /agents/runs/{run_id}."""
    from .tasks import run_onboarding  # imported here so the API starts even if Celery config is broken

    _redis_or_503()
    run_id = req.run_id or uuid.uuid4().hex[:12]
    task_id = f"run-{run_id}-{uuid.uuid4().hex[:6]}"
    save_run_fields(run_id, source_id=req.source_id, file_path=req.file_path,
                    celery_task_id=task_id, status="QUEUED")
    EventPublisher(run_id, req.source_id).publish("RUN_QUEUED", celery_task_id=task_id)
    run_onboarding.apply_async(args=[req.model_dump() | {"run_id": run_id}], task_id=task_id)
    return RunAccepted(run_id=run_id, celery_task_id=task_id)


@app.post("/agents/run/sync", tags=["runs"])
async def run_sync(req: RunRequest) -> dict[str, Any]:
    """Debug only: run the pipeline inside the API process and return the full result (no queue)."""
    run_id = req.run_id or uuid.uuid4().hex[:12]
    state = new_state(run_id, req.source_id, req.file_path, req.source_name, req.source_type)
    final = await run_pipeline(state, EventPublisher(run_id, req.source_id))
    return public_result(final)


@app.get("/agents/runs/{run_id}", tags=["runs"])
def get_run(run_id: str) -> dict[str, Any]:
    """Run status (QUEUED, ANALYZING, DONE, FAILED), current agent, and the results once finished."""
    r = _redis_or_503()
    info = r.hgetall(run_key(run_id))
    if not info:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown run {run_id}")
    raw = r.get(run_key(run_id) + ":result")
    return {"run_id": run_id, **info, "result": json.loads(raw) if raw else None}


@app.get("/agents/runs/{run_id}/log", tags=["runs"])
def get_run_log(run_id: str) -> dict[str, Any]:
    """Every event of the run, in order (step-by-step execution log)."""
    r = _redis_or_503()
    events = [json.loads(e) for e in r.lrange(run_key(run_id) + ":log", 0, -1)]
    if not events and not r.exists(run_key(run_id)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown run {run_id}")
    return {"run_id": run_id, "events": events}


@app.get("/health", tags=["system"])
def health() -> dict[str, Any]:
    """Checks Redis, counts live workers and shows the LLM / tracing configuration."""
    r = redis_client()
    redis_ok = False
    if r is not None:
        try:
            redis_ok = bool(r.ping())
        except Exception:
            redis_ok = False
    workers: list[str] = []
    if redis_ok:
        try:
            from .celery_app import celery_app

            replies = celery_app.control.ping(timeout=1.0) or []
            workers = sorted(name for reply in replies for name in reply)
        except Exception:
            workers = []
    body = {
        "status": "ok" if redis_ok else "degraded",
        "redis": "up" if redis_ok else "down",
        "workers": workers,
        "llm": {"provider": config.LLM_PROVIDER, "model": llm.model_name(), "configured": llm.available()},
        "tracing": "langfuse" if tracing.enabled() else "off",
        "mcp": {k: (v or "stdio") for k, v in config.MCP_URLS.items()},
    }
    if not redis_ok:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, body)
    return body
