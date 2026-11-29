"""Progress events, published to Redis Pub/Sub for Spring Boot (which forwards them over SSE).

Every event is also appended to the run's log and the run's status hash, so
`GET /agents/runs/{id}` and `/log` can answer without Spring Boot, and a client
that reconnects can get the current state.

Redis keys:
  channel  dataonboard:events          all events (Spring Boot filters by source_id)
  hash     dataonboard:run:{run_id}     status, step, celery_task_id, trace...
  list     dataonboard:run:{run_id}:log every event, in order
  string   dataonboard:run:{run_id}:result  final result JSON
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from . import config

log = logging.getLogger(__name__)

TOTAL_STEPS = 4
AGENT_STEPS = {"schema": 1, "quality": 2, "readiness": 3, "preparation": 4}
EVENT_STATUS = {
    "RUN_QUEUED": "QUEUED",
    "RUN_STARTED": "ANALYZING",
    "RUN_RETRYING": "QUEUED",
    "RUN_COMPLETED": "DONE",
    "RUN_FAILED": "FAILED",
}

_redis = None
_redis_failed = False


def redis_client():
    """Shared Redis client, or None if Redis is not reachable (CLI mode keeps working)."""
    global _redis, _redis_failed
    if _redis is not None or _redis_failed:
        return _redis
    try:
        import redis

        client = redis.Redis.from_url(config.REDIS_URL, decode_responses=True, socket_connect_timeout=2)
        client.ping()
        _redis = client
    except Exception as exc:
        log.warning("Redis not reachable (%s): events are only logged locally", exc)
        _redis_failed = True
    return _redis


def run_key(run_id: str | int) -> str:
    return f"dataonboard:run:{run_id}"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class EventPublisher:
    def __init__(self, run_id: str | int, source_id: str | int | None, echo: bool = False):
        self.run_id = run_id
        self.source_id = source_id
        self.echo = echo
        self.history: list[dict[str, Any]] = []

    def publish(self, event: str, agent: str | None = None, **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": self.run_id,
            "source_id": self.source_id,
            "event": event,
            "agent": agent,
            "step": AGENT_STEPS.get(agent or "", None),
            "total_steps": TOTAL_STEPS,
            "timestamp": now_iso(),
        }
        payload.update({k: v for k, v in extra.items() if v is not None})
        self.history.append(payload)
        if self.echo:
            bits = [payload["timestamp"][11:19], event]
            if agent:
                bits.append(agent)
            if "duration_ms" in payload:
                bits.append(f"{payload['duration_ms']} ms")
            if "error" in payload:
                bits.append(f"error={payload['error']}")
            print("  [event] " + " ".join(bits), flush=True)

        r = redis_client()
        if r is not None:
            try:
                data = json.dumps(payload, default=str)
                key = run_key(self.run_id)
                status_fields: dict[str, Any] = {"last_event": event, "updated_at": payload["timestamp"]}
                if event in EVENT_STATUS:
                    status_fields["status"] = EVENT_STATUS[event]
                if agent:
                    status_fields["current_agent"] = agent
                    status_fields["step"] = payload["step"] or 0
                if self.source_id is not None:
                    status_fields["source_id"] = self.source_id
                pipe = r.pipeline()
                pipe.hset(key, mapping={k: str(v) for k, v in status_fields.items()})
                pipe.rpush(key + ":log", data)
                pipe.expire(key, config.RUN_TTL_SECONDS)
                pipe.expire(key + ":log", config.RUN_TTL_SECONDS)
                pipe.publish(config.EVENTS_CHANNEL, data)
                pipe.execute()
            except Exception as exc:  # events are best-effort: never fail the run
                log.warning("could not publish %s: %s", event, exc)
        return payload


def save_run_fields(run_id: str | int, **fields: Any) -> None:
    r = redis_client()
    if r is None:
        return
    try:
        r.hset(run_key(run_id), mapping={k: str(v) for k, v in fields.items() if v is not None})
        r.expire(run_key(run_id), config.RUN_TTL_SECONDS)
    except Exception as exc:
        log.warning("could not save run fields: %s", exc)


def save_result(run_id: str | int, result: dict[str, Any]) -> None:
    r = redis_client()
    if r is None:
        return
    try:
        r.set(run_key(run_id) + ":result", json.dumps(result, default=str), ex=config.RUN_TTL_SECONDS)
    except Exception as exc:
        log.warning("could not save result: %s", exc)
