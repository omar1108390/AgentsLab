"""The Celery task executed by the workers: run the agents, deliver the result, report progress."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx
from celery.exceptions import SoftTimeLimitExceeded

from . import config
from .celery_app import celery_app
from .events import EventPublisher, save_result, save_run_fields
from .mcp_client import TransientError
from .orchestrator import run_pipeline
from .state import new_state, public_result

log = logging.getLogger(__name__)


def deliver_result(run_id: str, result: dict[str, Any]) -> bool:
    """POST the result to Spring Boot (/internal/runs/{id}/result). Returns True if delivered."""
    if not config.BACKEND_URL:
        return False
    url = f"{config.BACKEND_URL.rstrip('/')}/internal/runs/{run_id}/result"
    for attempt in range(3):
        try:
            resp = httpx.post(url, json=result, timeout=30,
                              headers={"X-Internal-Token": config.INTERNAL_API_TOKEN})
            if resp.status_code < 300:
                return True
            log.warning("callback %s answered %s: %s", url, resp.status_code, resp.text[:300])
            if 400 <= resp.status_code < 500:
                return False  # our payload is wrong: retrying will not help
        except httpx.HTTPError as exc:
            log.warning("callback %s failed (attempt %d): %s", url, attempt + 1, exc)
        time.sleep(2 ** attempt)
    return False


def _failed_state(state: dict[str, Any], error: str, agent: str = "orchestrator") -> dict[str, Any]:
    return {**state, "status": "FAILED", "errors": (state.get("errors") or []) + [{"agent": agent, "error": error}]}


@celery_app.task(bind=True, name="dataonboard.run_onboarding", max_retries=config.TASK_MAX_RETRIES)
def run_onboarding(self, payload: dict[str, Any]) -> dict[str, Any]:
    run_id = str(payload["run_id"])
    source_id = payload.get("source_id")
    attempt = self.request.retries + 1
    publisher = EventPublisher(run_id, source_id)
    publisher.publish("RUN_STARTED", attempt=attempt, worker=self.request.hostname)
    save_run_fields(run_id, attempt=attempt, worker=self.request.hostname, started_at=publisher.history[-1]["timestamp"])

    state = new_state(
        run_id=run_id,
        source_id=source_id,
        file_path=payload["file_path"],
        source_name=payload.get("source_name"),
        source_type=payload.get("source_type", "FILE"),
        attempt=attempt,
    )
    start = time.perf_counter()
    try:
        final = asyncio.run(run_pipeline(state, publisher))
    except TransientError as exc:
        if self.request.retries < self.max_retries:
            delay = 5 * 2 ** self.request.retries
            publisher.publish("RUN_RETRYING", error=str(exc), attempt=attempt, retry_in_s=delay)
            raise self.retry(exc=exc, countdown=delay)
        final = _failed_state(state, f"Gave up after {attempt} attempts: {exc}")
    except SoftTimeLimitExceeded:
        final = _failed_state(state, f"Time limit of {config.TASK_TIME_LIMIT}s exceeded")
    except Exception as exc:  # unexpected bug: report it instead of leaving the run hanging
        log.exception("run %s crashed", run_id)
        final = _failed_state(state, f"{type(exc).__name__}: {exc}")

    duration = int((time.perf_counter() - start) * 1000)
    result = public_result(final)
    result["duration_ms"] = duration
    save_result(run_id, result)
    delivered = deliver_result(run_id, result)
    readiness = result.get("readiness") or {}
    save_run_fields(run_id, trace_id=result.get("trace_id"), trace_url=result.get("trace_url"),
                    readiness_score=readiness.get("readiness_score"), callback_delivered=delivered)

    if result["status"] == "DONE":
        publisher.publish("RUN_COMPLETED", duration_ms=duration, readiness_score=readiness.get("readiness_score"),
                          readiness_status=readiness.get("status"), trace_url=result.get("trace_url"),
                          callback_delivered=delivered)
    else:
        errors = result.get("errors") or [{}]
        publisher.publish("RUN_FAILED", duration_ms=duration, error=errors[-1].get("error"),
                          trace_url=result.get("trace_url"), callback_delivered=delivered)
    return {"run_id": run_id, "status": result["status"], "readiness_score": readiness.get("readiness_score"),
            "callback_delivered": delivered}
