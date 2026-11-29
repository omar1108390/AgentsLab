"""Run the whole pipeline from the command line (no queue, no backend).

    cd agent-service
    python -m app.cli ../sample-data/transactions_dirty.csv --out ../out/dirty

The MCP servers are spawned over stdio unless MCP_*_URL variables are set.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
import uuid
from pathlib import Path

from .events import EventPublisher
from .orchestrator import run_pipeline
from .state import new_state, public_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DataOnboard AI - analyze a dataset from the command line")
    parser.add_argument("file", help="CSV or JSON file (local path or s3://bucket/key)")
    parser.add_argument("--out", help="directory where the generated artifacts are written")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    parser.add_argument("--name", help="source name (default: file name)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    run_id = "cli-" + uuid.uuid4().hex[:8]
    path = args.file if args.file.startswith("s3://") else str(Path(args.file).resolve())
    state = new_state(run_id=run_id, source_id="cli", file_path=path, source_name=args.name)
    publisher = EventPublisher(run_id, "cli", echo=not args.json)

    start = time.perf_counter()
    final = asyncio.run(run_pipeline(state, publisher))
    elapsed = time.perf_counter() - start
    result = public_result(final)

    if args.out and result["artifacts"]:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        for a in result["artifacts"]:
            (out / a["file_name"]).write_text(a["content"], encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0 if result["status"] == "DONE" else 1

    print()
    if result["status"] != "DONE":
        print(f"Run {run_id} FAILED after {elapsed:.1f}s")
        for e in result["errors"]:
            print(f"  - [{e['agent']}] {e['error']}")
        return 1
    s, q, r = result["schema"], result["quality"], result["readiness"]
    print(f"Run {run_id} finished in {elapsed:.1f}s")
    print(f"  Dataset : {s['file_name']} - {s['row_count']} rows, {s['column_count']} columns, key={s['primary_key']}")
    print(f"  About   : {s['description']}")
    print(f"  Quality : {q['quality_status']} (missing={q['missing_values']}, duplicates={q['duplicate_rows']}, "
          f"invalid={q['invalid_values']}, invalid_dates={q['invalid_dates']}, outliers={q['outlier_counts']})")
    print(f"  Score   : {r['readiness_score']}/100 -> {r['status']}")
    for k, v in r["components"].items():
        print(f"            {k:<13}{v['score'] * 100:6.1f}%  (weight {int(v['weight'] * 100)}%)")
    for issue in r["issues"]:
        print(f"  ! {issue}")
    if args.out:
        print(f"  Artifacts written to {Path(args.out).resolve()}:")
        for a in result["artifacts"]:
            print(f"     - {a['file_name']} ({a['size_bytes']} bytes)")
    if result.get("trace_url"):
        print(f"  Trace   : {result['trace_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
