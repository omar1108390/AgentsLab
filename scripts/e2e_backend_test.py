"""Full-stack end-to-end test through the Spring Boot API (what the React dashboard will do).

    docker compose up -d --build --scale worker=2
    python scripts/e2e_backend_test.py

For each sample dataset: upload -> open the SSE stream -> analyze (all at once) -> wait for
RUN_COMPLETED on the stream -> read the report -> download an artifact -> review.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
API = os.getenv("BACKEND", "http://localhost:8080")
FILES = {"transactions_dirty.csv": "REJECTED", "transactions_clean.csv": "APPROVED", "users.json": "APPROVED"}
TIMEOUT_S = 180


def wait_for_backend() -> None:
    for _ in range(90):
        try:
            if httpx.get(f"{API}/actuator/health", timeout=3).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    raise SystemExit("backend not healthy")


def watch(source_id: int, name: str, events: list, done: threading.Event, t0: float) -> None:
    """Read the SSE stream until RUN_COMPLETED / RUN_FAILED."""
    with httpx.stream("GET", f"{API}/api/sources/{source_id}/events", timeout=TIMEOUT_S) as resp:
        event = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:") and event:
                data = json.loads(line[5:])
                events.append((event, data))
                agent = data.get("agent") or data.get("currentAgent") or ""
                print(f"  {time.perf_counter() - t0:6.2f}s  {name:<24} {event:<15} {agent}")
                if event in ("RUN_COMPLETED", "RUN_FAILED"):
                    done.set()
                    return
                event = None


def main() -> int:
    wait_for_backend()
    c = httpx.Client(base_url=API, timeout=30)
    t0 = time.perf_counter()
    sources = {}
    for name in FILES:
        with open(ROOT / "sample-data" / name, "rb") as f:
            r = c.post("/api/sources/upload", files={"file": (name, f)})
        assert r.status_code == 201, r.text
        sources[name] = r.json()["id"]
    print("uploaded:", sources)

    streams = {}
    for name, sid in sources.items():
        events, done = [], threading.Event()
        threading.Thread(target=watch, args=(sid, name, events, done, t0), daemon=True).start()
        streams[name] = (events, done)
    time.sleep(1)  # let the streams connect

    for name, sid in sources.items():
        start = time.perf_counter()
        r = c.post(f"/api/sources/{sid}/analyze")
        assert r.status_code == 202, r.text
        print(f"POST /analyze {name}: 202 in {(time.perf_counter() - start) * 1000:.0f} ms, run {r.json()['runId']}")

    ok = True
    for name, (events, done) in streams.items():
        if not done.wait(TIMEOUT_S):
            print(f"TIMEOUT waiting for {name}")
            ok = False
    print()
    for name, sid in sources.items():
        events = [e for e, _ in streams[name][0]]
        report = c.get(f"/api/sources/{sid}/report")
        if report.status_code != 200:
            print(f"{name}: no report ({report.status_code}) events={events}")
            ok = False
            continue
        rep = report.json()
        arts = rep["artifacts"]
        sql = next(a for a in arts if a["type"] == "SQL")
        dl = c.get(sql["downloadUrl"])
        decision = FILES[name]
        rv = c.post(f"/api/sources/{sid}/review", json={"decision": decision, "comment": "e2e test"})
        final = c.get(f"/api/sources/{sid}").json()["status"]
        checks = {
            "stream starts with status": events[:1] == ["status"],
            "4 agents streamed": events.count("AGENT_FINISHED") == 4,
            "completed": "RUN_COMPLETED" in events,
            "awaiting review": rep["source"]["status"] == "AWAITING_REVIEW",
            "5 artifacts": len(arts) == 5,
            "sql download": dl.status_code == 200 and "CREATE TABLE" in dl.text,
            "review saved": rv.status_code == 201 and final == decision,
        }
        good = all(checks.values())
        ok &= good
        print(f"{name:<24} score={rep['run']['readinessScore']} ({rep['run']['readinessStatus']}) -> {final:<8} "
              + ("OK" if good else "FAILED: " + ", ".join(k for k, v in checks.items() if not v)))
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
