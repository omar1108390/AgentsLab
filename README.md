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
| 5 | Spring Boot backend: REST API, MinIO storage, result callback, SSE live events | done, tested end to end in Docker |
| 6 | React dashboard: sources, upload / API import, live progress, report, review, history | done, tested in Docker |
| 7-8 | Integration tests, documentation, presentation | to do |

## Layout

```
frontend/        React 19 + Vite dashboard, served by nginx in Docker                 (TypeScript)
backend/         Spring Boot 4 REST API: sources, analyses, SSE, reports, reviews     (Java 17)
agent-service/   FastAPI Agent API, Celery task, LangGraph orchestrator, 4 agents   (Python)
mcp-servers/     3 MCP servers + the data tools they expose (Pandas)                 (Python)
sample-data/     generate.py -> transactions_clean.csv, transactions_dirty.csv, users.json
scripts/         e2e_queue_test.py (agent layer only), e2e_backend_test.py (full stack via the REST API),
                 screenshot.py (headless browser screenshots for the report / slides)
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

### 2. Docker (everything)

```bash
cp .env.example .env                # optional: LLM and Langfuse keys
docker compose up -d --build --scale worker=2
python scripts/e2e_backend_test.py  # upload, live SSE progress, report, download, review for 3 datasets
```

- **Dashboard: http://localhost:3000**
- Backend Swagger: http://localhost:8080/swagger-ui.html
- Agent API Swagger: http://localhost:8000/docs
- MinIO console: http://localhost:9001 (minioadmin / minioadmin)
- PostgreSQL: `localhost:5433` (host port 5433 so it does not clash with a local PostgreSQL)

Frontend development: `cd frontend && npm install && npm run dev` (http://localhost:5173, proxies `/api` to :8080).

To run the backend outside Docker: `cd backend && ./mvnw spring-boot:run`, and start the workers with
`BACKEND_URL=http://host.docker.internal:8080 docker compose up -d agent-api worker`.

### 3. Tests

```bash
.venv/Scripts/python -m pytest mcp-servers/tests
cd agent-service && ../.venv/Scripts/python -m pytest tests
cd backend && ./mvnw test            # H2 database, MinIO and Agent API mocked
cd frontend && npm test              # live-progress state machine
```

## LLM and tracing

- `LLM_PROVIDER=groq` + `GROQ_API_KEY`, or `LLM_PROVIDER=ollama` (`docker compose --profile ollama up`).
  With `none`, or when the LLM fails, agents use template text. **Numbers always come from code.**
- Langfuse is on when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set. Set `LANGFUSE_PROJECT_ID`
  to get trace links without an extra API call. If Langfuse is unreachable, runs continue normally.

## Main REST API (Spring Boot, :8080)

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/sources/upload` | Upload a CSV / JSON file (multipart `file`, optional `name`) |
| POST | `/api/sources/from-api` | `{"name", "url"}`: import JSON from an external REST API |
| GET | `/api/sources`, `/api/sources/{id}` | List / get sources (with their latest run) |
| POST | `/api/sources/{id}/analyze` | Queue the analysis: `202 {"runId", "status": "QUEUED"}` |
| GET | `/api/sources/{id}/events` | **SSE**: `status` event first, then the worker events below |
| GET | `/api/sources/{id}/status` | Current status and step (SSE fallback) |
| GET | `/api/sources/{id}/report` | Schema, quality, readiness, agent timings, artifacts, trace link |
| GET | `/api/sources/{id}/artifacts`, `/api/artifacts/{id}/download` | Generated files |
| POST | `/api/sources/{id}/review` | `{"decision": "APPROVED" or "REJECTED", "comment"}` |
| GET | `/api/sources/{id}/runs`, `/api/sources/{id}/reviews` | History |

## Contract between the backend and the agent layer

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
