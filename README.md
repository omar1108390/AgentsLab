# DataOnboard AI

A team of AI agents that inspects a new dataset, checks its quality, scores its readiness and
generates the files needed to integrate it into a data platform. The full design is in
[DataOnboard-AI-Project.md](DataOnboard-AI-Project.md).

## Status

| Phase | Content | State |
|---|---|---|
| 0 | Docker Compose (Redis, PostgreSQL, MinIO), sample datasets, `.env.example` | done |
| 1 | Data tools + 3 MCP servers (inspection, quality, preparation) | done, tested |
| 2 | 4 agents + LangGraph orchestrator + readiness formula + CLI | done, tested |
| 3 | Celery workers + Redis queue + FastAPI Agent API + progress events | done, tested end to end in Docker |
| 4 | Langfuse tracing (agent / tool / LLM spans, trace id per run) | wired in; needs real keys to see traces |
| 5 | Spring Boot backend (REST, SSE, persistence, callback endpoint) | to do |
| 6 | React dashboard | to do |
| 7-8 | Integration tests, documentation, presentation | to do |

## Layout

```
agent-service/   FastAPI Agent API, Celery task, LangGraph orchestrator, 4 agents   (Python)
mcp-servers/     3 MCP servers + the data tools they expose (Pandas)                 (Python)
sample-data/     generate.py -> transactions_clean.csv, transactions_dirty.csv, users.json
scripts/         e2e_queue_test.py: end-to-end test of the asynchronous layer
docker-compose.yml
```

## Run it

### 1. Command line (no Docker, quickest)

```bash
python -m venv .venv
.venv/Scripts/pip install -r agent-service/requirements.txt -r mcp-servers/requirements.txt pytest   # Windows
python sample-data/generate.py
cd agent-service
python -m app.cli ../sample-data/transactions_dirty.csv --out ../out/dirty
```

The CLI starts the MCP servers itself (stdio), runs the 4 agents, prints the report and writes the 5
artifacts (`schema.json`, `create_table.sql`, `ingestion_config.json`, `data_dictionary.md`,
`quality_report.md`).

### 2. Docker (queue + workers)

```bash
cp .env.example .env              # optional: LLM and Langfuse keys
docker compose up -d --build --scale worker=2
python scripts/e2e_queue_test.py  # uploads the samples to MinIO, queues 3 runs, prints live events
```

- Agent API Swagger: http://localhost:8000/docs
- MinIO console: http://localhost:9001 (minioadmin / minioadmin)

### 3. Tests

```bash
.venv/Scripts/python -m pytest mcp-servers/tests
cd agent-service && ../.venv/Scripts/python -m pytest tests
```

## LLM and tracing

- `LLM_PROVIDER=groq` + `GROQ_API_KEY`, or `LLM_PROVIDER=ollama` (`docker compose --profile ollama up`).
  With `none`, or when the LLM fails, agents use template text. **Numbers always come from code.**
- Langfuse is on when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set. Set `LANGFUSE_PROJECT_ID`
  to get trace links without an extra API call. If Langfuse is unreachable, runs continue normally.

## Contract for the Spring Boot backend (Phase 5)

**Enqueue:** `POST http://agent-api:8000/agents/run`
```json
{"run_id": "17", "source_id": "42", "file_path": "s3://dataonboard/sources/42/transactions.csv",
 "source_name": "transactions.csv", "source_type": "FILE"}
```
-> `202 {"run_id": "17", "celery_task_id": "...", "status": "QUEUED"}`

**Events:** subscribe to the Redis channel `dataonboard:events`, filter on `source_id`, forward over SSE.
Events: `RUN_QUEUED`, `RUN_STARTED`, `AGENT_STARTED`, `AGENT_FINISHED`, `AGENT_FAILED`, `RUN_RETRYING`
(added: a temporary error, the run goes back to the queue), `RUN_COMPLETED`, `RUN_FAILED`.

**Result callback:** when `BACKEND_URL` is set, the worker calls
`POST {BACKEND_URL}/internal/runs/{run_id}/result` with header `X-Internal-Token: $INTERNAL_API_TOKEN`
**before** publishing `RUN_COMPLETED` / `RUN_FAILED`. Body: `run_id, source_id, status (DONE|FAILED),
schema, profile, quality, readiness, artifacts[{type, file_name, content_type, size_bytes, content}],
agent_results[{agent_name, status, duration_ms, output}], errors, trace_id, trace_url, attempt, duration_ms`.
The same result is also readable at `GET /agents/runs/{run_id}`.

## Readiness score

`round(100 * (0.35*completeness + 0.20*uniqueness + 0.30*validity + 0.15*consistency))` in
`agent-service/app/agents/readiness_agent.py`. Validity counts type-invalid values (bad dates, non-numbers,
malformed emails) and inconsistently spelled categories. Consistency is the share of columns with no such values.
