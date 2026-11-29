"""End-to-end test of the asynchronous agent layer (no Spring Boot needed).

    docker compose up -d --build --scale worker=2
    python scripts/e2e_queue_test.py

1. uploads the sample datasets to MinIO
2. subscribes to the Redis event channel (what Spring Boot will do)
3. enqueues all runs at once with POST /agents/run (each must answer 202 quickly)
4. prints the live events, then checks GET /agents/runs/{id} for every run
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx
import redis
from minio import Minio

ROOT = Path(__file__).resolve().parents[1]
AGENT_API = os.getenv("AGENT_API", "http://localhost:8000")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
BUCKET = os.getenv("MINIO_BUCKET", "dataonboard")
FILES = ["transactions_dirty.csv", "transactions_clean.csv", "users.json"]
TIMEOUT_S = 180


def upload(files: list[str], prefix: str) -> dict[str, str]:
    client = Minio("localhost:9000", access_key=os.getenv("MINIO_ROOT_USER", "minioadmin"),
                   secret_key=os.getenv("MINIO_ROOT_PASSWORD", "minioadmin"), secure=False)
    paths = {}
    for name in files:
        key = f"{prefix}/{name}"
        client.fput_object(BUCKET, key, str(ROOT / "sample-data" / name))
        paths[name] = f"s3://{BUCKET}/{key}"
    return paths


def main() -> int:
    health = httpx.get(f"{AGENT_API}/health", timeout=10).json()
    print("health:", json.dumps(health))
    prefix = f"e2e/{uuid.uuid4().hex[:6]}"
    paths = upload(FILES, prefix)

    r = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    pubsub = r.pubsub()
    pubsub.subscribe("dataonboard:events")
    pubsub.get_message(timeout=1)  # subscription confirmation
    run_ids: dict[str, str] = {}
    finished: dict[str, dict] = {}
    t0 = time.perf_counter()

    def listen():
        while len(finished) < len(FILES) and time.perf_counter() - t0 < TIMEOUT_S:
            msg = pubsub.get_message(timeout=1)
            if not msg or msg["type"] != "message":
                continue
            ev = json.loads(msg["data"])
            if ev["run_id"] not in run_ids.values():
                continue
            name = next(k for k, v in run_ids.items() if v == ev["run_id"])
            extra = ""
            if ev.get("duration_ms") is not None:
                extra += f" {ev['duration_ms']}ms"
            if ev.get("readiness_score") is not None:
                extra += f" score={ev['readiness_score']}"
            if ev.get("worker"):
                extra += f" on {ev['worker']}"
            if ev.get("error"):
                extra += f" error={ev['error'][:120]}"
            print(f"  {time.perf_counter() - t0:6.2f}s  {name:<24} {ev['event']:<15} {ev.get('agent') or '':<12}{extra}")
            if ev["event"] in ("RUN_COMPLETED", "RUN_FAILED"):
                finished[ev["run_id"]] = ev

    listener = threading.Thread(target=listen, daemon=True)
    listener.start()

    for i, name in enumerate(FILES, 1):
        start = time.perf_counter()
        resp = httpx.post(f"{AGENT_API}/agents/run", timeout=10, json={
            "run_id": f"e2e-{uuid.uuid4().hex[:6]}", "source_id": str(i),
            "file_path": paths[name], "source_name": name})
        ms = (time.perf_counter() - start) * 1000
        assert resp.status_code == 202, resp.text
        run_ids[name] = resp.json()["run_id"]
        print(f"POST /agents/run {name}: {resp.status_code} in {ms:.0f} ms -> run_id={run_ids[name]}")

    listener.join(TIMEOUT_S)
    ok = True
    print()
    for name, run_id in run_ids.items():
        run = httpx.get(f"{AGENT_API}/agents/runs/{run_id}", timeout=10).json()
        res = run.get("result") or {}
        rd = res.get("readiness") or {}
        arts = [a["file_name"] for a in res.get("artifacts") or []]
        print(f"{name:<24} status={run.get('status'):<7} score={rd.get('readiness_score')} ({rd.get('status')}) "
              f"worker={run.get('worker')} artifacts={len(arts)}")
        ok &= run.get("status") == "DONE" and len(arts) == 5
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
