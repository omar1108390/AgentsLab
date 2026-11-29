# DataOnboard AI: Multi-Agent Data Source Onboarding System

> An academic project: a team of AI agents that inspects a new dataset, checks its quality, scores its readiness, and generates the files needed to integrate it into a data platform. Analyses run **asynchronously** through a queue, the dashboard shows **live progress**, every agent step is **traced and observable**, and a human data engineer approves or rejects the result.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Modifications Made to the Original Idea](#2-modifications-made-to-the-original-idea)
3. [System Architecture](#3-system-architecture)
4. [Technology Stack](#4-technology-stack)
5. [The Agents](#5-the-agents)
6. [MCP Servers (Agent Tools)](#6-mcp-servers-agent-tools)
7. [Advanced Components: Queue, Live Progress, Observability](#7-advanced-components-queue-live-progress-observability)
8. [APIs](#8-apis)
9. [Workflow](#9-workflow)
10. [Data Model](#10-data-model)
11. [Readiness Score](#11-readiness-score)
12. [Project Structure](#12-project-structure)
13. [Tasks to Do (Roadmap)](#13-tasks-to-do-roadmap)
14. [Diagrams for the Presentation](#14-diagrams-for-the-presentation)
15. [Demo Scenario](#15-demo-scenario)
16. [Risks and Simplifications](#16-risks-and-simplifications)

---

## 1. Project Overview

### The problem

When a company wants to add a new dataset to its data platform, a data engineer has to do many repetitive steps by hand:

| Manual step | Time-consuming because... |
|---|---|
| Inspect the file | Every file has a different format and layout |
| Understand the structure | Types and relationships are rarely documented |
| Find quality problems | Missing values, duplicates and bad dates hide in thousands of rows |
| Decide if it is usable | Needs experience and judgment |
| Write ingestion config and SQL | Repetitive and error-prone |
| Write documentation | Often skipped |
| Validate before deployment | Last safety check |

### The solution

**DataOnboard AI** automates these steps with specialized AI agents. The user gives the system a data source (a file upload or a REST API URL). The analysis is queued and processed in the background by worker processes. The user watches progress live, then reviews a report plus ready-to-use artifacts and decides.

### Goals

- Show a **multi-agent architecture** with an orchestrator and specialized agents.
- Build and use **several APIs** (REST API, agent API, external API ingestion).
- Use **MCP** so agents discover and call tools in a standard way.
- Use an **asynchronous, queue-based design** so the system scales and never blocks.
- Provide **real-time feedback** (live progress) and **full observability** of the AI agents.
- Keep a **human in the loop** for final validation.
- Deliver **clear diagrams** that explain the system design.

### One-sentence pitch

> "Upload a dataset, and a team of AI agents, running in background workers, tells you what is inside it, what is wrong with it, whether it is ready, and generates everything needed to load it. You watch it happen live, and then an engineer approves."

---

## 2. Modifications Made to the Original Idea

| # | Change | Why |
|---|---|---|
| 1 | **Two backend services:** Spring Boot (main REST API) and a Python FastAPI service (agent API) | Gives a real service-to-service API architecture to present |
| 2 | **Two source types:** file upload (CSV/JSON) **and** import from an external REST API URL | Directly satisfies "use APIs" and shows the system consuming an API |
| 3 | **MCP is part of the MVP** (3 small MCP servers) | MCP is the interesting technical part, so it should not be optional |
| 4 | **Readiness Agent is a real agent** (4 agents total) | Clearer separation of responsibilities |
| 5 | **Readiness score uses a clear formula** (rule-based, the LLM only writes the explanation) | Reproducible, explainable and easier to test |
| 6 | **Swagger/OpenAPI documentation** on both APIs | Easy to demo and to include in the presentation |
| 7 | **Removed:** ML anomaly detection, lineage, auto database discovery | Out of scope. Listed as "future work" only |
| 8 | **NEW: Redis + Celery** for asynchronous background processing | Non-blocking API, parallel analyses, retries, horizontal scaling |
| 9 | **NEW: Live progress with Server-Sent Events (SSE)** | The dashboard updates in real time instead of the user refreshing |
| 10 | **NEW: Langfuse** for tracing and observability of agents, LLM calls and tool calls | Replaces the simple "run history" with real observability: latency, tokens, errors and full traces |

---

## 3. System Architecture

### 3.1 High-level architecture

```mermaid
flowchart TB
    User([Data Engineer / User])

    subgraph FE[Frontend]
        React[React Dashboard]
    end

    subgraph BE[Backend Layer]
        Spring[Spring Boot REST API<br/>Business logic, persistence, SSE]
    end

    subgraph Q[Messaging Layer]
        Redis[(Redis<br/>Job queue and Pub/Sub)]
    end

    subgraph AG[Agent Layer - Python]
        FastAPI[FastAPI Agent API]
        Worker[Celery Workers x N]
        Orch[LangGraph Orchestrator]
        SA[Schema Agent]
        QA[Quality Agent]
        RA[Readiness Agent]
        PA[Preparation Agent]
    end

    subgraph MCP[MCP Tool Servers]
        M1[Data Inspection MCP]
        M2[Data Quality MCP]
        M3[Data Preparation MCP]
    end

    subgraph DATA[Storage]
        PG[(PostgreSQL)]
        MinIO[(MinIO Object Storage)]
    end

    LLM[[LLM: Groq API or Ollama]]
    LF[[Langfuse<br/>Observability]]
    Ext[[External REST API<br/>data source]]

    User --> React
    React -->|REST/JSON| Spring
    Spring -->|SSE live events| React
    Spring -->|REST| FastAPI
    Spring --> PG
    Spring --> MinIO
    Spring -.->|fetch JSON| Ext
    Spring -.->|subscribe events| Redis
    FastAPI -->|enqueue job| Redis
    Redis -->|deliver job| Worker
    Worker -->|publish progress| Redis
    Worker --> Orch
    Orch --> SA
    Orch --> QA
    Orch --> RA
    Orch --> PA
    SA -->|MCP| M1
    QA -->|MCP| M2
    PA -->|MCP| M3
    SA --> LLM
    QA --> LLM
    RA --> LLM
    PA --> LLM
    Worker -.->|traces| LF
    Worker -->|result callback| Spring
    M1 --> MinIO
    M2 --> MinIO
    M3 --> MinIO
```

### 3.2 Layers explained simply

| Layer | Role | Plain-English explanation |
|---|---|---|
| **Frontend** (React) | What the user sees | Upload page, live progress, results page, approve/reject buttons |
| **Backend** (Spring Boot) | The "manager" of the app | Receives requests, stores data, queues analyses, streams live events, saves the review decision |
| **Messaging layer** (Redis) | The "post office" | Holds the waiting jobs and carries progress messages |
| **Agent layer** (FastAPI + Celery + LangGraph) | The "brain" | FastAPI accepts jobs, workers pick them up and run the AI agents in the right order |
| **MCP servers** | The "toolbox" | Small servers that offer tools like `detect_duplicates()` |
| **Storage** | Memory | PostgreSQL stores records, MinIO stores files |
| **LLM** | Language model | Helps agents explain and reason (Groq or Ollama) |
| **Langfuse** | The "flight recorder" | Records everything the agents and the LLM did, for debugging and analysis |

### 3.3 Why this split?

- **Spring Boot** is strong at REST APIs, validation, security and database access.
- **Python** is where the AI and data libraries (LangGraph, Pandas, MCP SDK) live.
- **Redis + Celery** decouple "receiving a request" from "doing the heavy work", which is the classic pattern for long-running jobs.
- Each part can be developed, tested and scaled independently.

### 3.4 Component diagram (who talks to whom)

```mermaid
flowchart LR
    A[React] -- "HTTP REST" --> B[Spring Boot :8080]
    B -- "SSE stream" --> A
    B -- "HTTP REST" --> C[FastAPI :8000]
    C -- "enqueue" --> R[(Redis :6379)]
    R -- "consume job" --> W[Celery Worker]
    W -- "publish events" --> R
    R -- "Pub/Sub" --> B
    W -- "HTTP callback" --> B
    W -- "MCP protocol" --> D[MCP Servers]
    W -- "HTTPS" --> E[Groq API]
    W -- "HTTP" --> F[Ollama :11434]
    W -- "HTTPS" --> L[Langfuse]
    B -- "JDBC" --> G[(PostgreSQL)]
    B -- "S3 API" --> H[(MinIO)]
    D -- "S3 API" --> H
```

### 3.5 Deployment view (Docker Compose)

Everything starts with one command: `docker compose up`.

| Service | Container | Port |
|---|---|---|
| React frontend | `frontend` | 3000 |
| Spring Boot API | `backend` | 8080 |
| FastAPI agent API | `agent-api` | 8000 |
| Celery worker (scalable) | `worker` | none |
| MCP servers | `mcp-servers` | internal |
| Redis | `redis` | 6379 |
| PostgreSQL | `postgres` | 5432 |
| MinIO | `minio` | 9000 / 9001 |
| Ollama (optional, local LLM) | `ollama` | 11434 |
| Langfuse (self-hosted) or Langfuse Cloud | see Section 7.3 | 3001 |

```mermaid
flowchart LR
    subgraph Compose[docker compose]
        FE[frontend]
        BE[backend]
        AGAPI[agent-api]
        W1[worker 1]
        W2[worker 2]
        W3[worker N]
        MCPS[mcp-servers]
        RD[(redis)]
        PGC[(postgres)]
        MN[(minio)]
        OL[ollama]
    end
    FE --> BE --> AGAPI --> RD
    RD --> W1
    RD --> W2
    RD --> W3
    W1 --> MCPS
    W2 --> MCPS
    W3 --> MCPS
    BE --> PGC
    BE --> MN
    W1 --> OL
```

> **Scaling demo:** `docker compose up --scale worker=3` runs three workers that process analyses in parallel.

---

## 4. Technology Stack

| Layer | Technology | Why this choice |
|---|---|---|
| Frontend | **React** (with Vite) | Popular, quick to build dashboards. The browser's built-in `EventSource` handles SSE |
| Main backend | **Spring Boot** (Java) | Strong REST API framework. `SseEmitter` for SSE, Spring Data Redis for Pub/Sub |
| Agent service | **Python + FastAPI** | Fast to build, automatic Swagger docs |
| Message broker and cache | **Redis** | Job queue for Celery plus Pub/Sub channel for live events |
| Background jobs | **Celery** | Standard Python task queue with retries, time limits and multiple workers |
| Live updates | **Server-Sent Events (SSE)** | One-way server-to-browser stream, simpler than WebSockets |
| Agent orchestration | **LangGraph** | Models agents as a graph with shared state |
| Agent tools | **MCP** (Python SDK, FastMCP) | Standard way to expose tools to agents |
| Observability | **Langfuse** | Traces, spans, token usage, latency and errors for LLM apps |
| LLM | **Groq API** (hosted, free tier) or **Ollama** (local) | Groq is fast, Ollama is private and free |
| Data processing | **Pandas** | Simple profiling and analysis |
| Database | **PostgreSQL** | Reliable relational database |
| File storage | **MinIO** | S3-compatible storage that runs locally |
| API documentation | **Swagger / OpenAPI** | Springdoc in Spring Boot, built into FastAPI |
| Packaging | **Docker Compose** | One command starts everything |
| Version control | **Git + GitHub** | Teamwork |

> **Keep it simple:** no Kubernetes, Kafka, Spark or Airflow. Redis and Docker Compose are enough.

---

## 5. The Agents

### 5.1 Overview

The **Orchestrator** (a LangGraph graph) runs four specialized agents in order. It runs **inside a Celery worker**. The agents share one **state object** that grows as each agent adds its results. After each step the orchestrator publishes a progress event.

```mermaid
flowchart LR
    Start([Job received from queue]) --> S[Schema Agent]
    S --> Q[Quality Agent]
    Q --> R[Readiness Agent]
    R --> P[Preparation Agent]
    P --> End([Done - awaiting human review])

    S -. error .-> E[Error Handler]
    Q -. error .-> E
    R -. error .-> E
    P -. error .-> E
    E --> Failed([Run marked FAILED])
```

### 5.2 Responsibilities

| Agent | Responsibility | Tools it uses (via MCP) | Example output |
|---|---|---|---|
| **Orchestrator** | Starts agents in order, passes shared state, publishes progress, handles errors | none | Run status and execution log |
| **Schema Agent** | Understands the dataset's structure | `inspect_file`, `detect_schema`, `profile_dataset` | Columns, data types, candidate keys, plain-language description |
| **Quality Agent** | Finds data problems | `check_null_values`, `detect_duplicates`, `detect_invalid_values`, `detect_outliers` | Missing values, duplicates, invalid dates, outliers |
| **Readiness Agent** | Decides if the data is ready to integrate | none (reads the other agents' results) | Score out of 100, status, list of risks and fixes |
| **Preparation Agent** | Generates integration files | `generate_sql`, `generate_ingestion_config`, `generate_documentation` | SQL DDL, JSON config, data dictionary, quality report |

### 5.3 Example outputs

**Schema Agent**

```json
{
  "file_name": "transactions.csv",
  "row_count": 10000,
  "columns": [
    {"name": "transaction_id",   "type": "integer",  "nullable": false, "candidate_key": true},
    {"name": "customer_id",      "type": "integer",  "nullable": true},
    {"name": "amount",           "type": "decimal",  "nullable": false},
    {"name": "currency",         "type": "string",   "nullable": false},
    {"name": "transaction_date", "type": "datetime", "nullable": true},
    {"name": "status",           "type": "string",   "nullable": false}
  ],
  "description": "Customer financial transactions with amount, currency and status."
}
```

**Quality Agent**

```json
{
  "missing_values": 125,
  "duplicate_rows": 34,
  "invalid_dates": 12,
  "outliers": {"amount": 7},
  "quality_status": "needs_attention"
}
```

**Readiness Agent**

```json
{
  "readiness_score": 82,
  "status": "conditionally_ready",
  "issues": [
    "Missing values in customer_id (1.2%)",
    "12 invalid transaction dates"
  ],
  "recommendations": [
    "Fill or reject rows with missing customer_id",
    "Fix or drop invalid dates before loading"
  ]
}
```

**Preparation Agent** produces five artifacts:

1. `schema.json`: schema definition
2. `create_table.sql`: SQL DDL and cleaning transformations
3. `ingestion_config.json`: ingestion configuration
4. `data_dictionary.md`: column-by-column documentation
5. `quality_report.md`: quality and readiness report

### 5.4 Shared state (LangGraph)

```python
class OnboardingState(TypedDict):
    run_id: str
    source_id: str
    file_path: str
    schema: dict          # filled by Schema Agent
    quality: dict         # filled by Quality Agent
    readiness: dict       # filled by Readiness Agent
    artifacts: list       # filled by Preparation Agent
    errors: list          # any errors collected
    status: str
```

### 5.5 What the LLM does and does not do

| Done by code (Pandas / MCP tools) | Done by the LLM |
|---|---|
| Counting nulls and duplicates | Writing the plain-language description of the dataset |
| Detecting types | Explaining the issues in readable sentences |
| Calculating the readiness score | Suggesting fixes |
| Generating SQL from the schema (template) | Writing documentation text |

> **Numbers come from code, explanations come from the LLM**, which avoids hallucinated statistics.

---

## 6. MCP Servers (Agent Tools)

### 6.1 What is MCP?

**MCP (Model Context Protocol)** is a standard way to expose tools to AI agents. Instead of hard-coding functions inside each agent, tools live in small servers. Agents **discover** the available tools and **call** them through the protocol.

```mermaid
sequenceDiagram
    participant Agent as Quality Agent
    participant Client as MCP Client
    participant Server as Data Quality MCP Server
    participant Store as MinIO

    Agent->>Client: I need to check duplicates
    Client->>Server: list_tools()
    Server-->>Client: [check_null_values, detect_duplicates, ...]
    Client->>Server: call_tool("detect_duplicates", file_path)
    Server->>Store: read file
    Store-->>Server: file content
    Server-->>Client: {"duplicate_rows": 34}
    Client-->>Agent: result
```

### 6.2 The three MCP servers

| MCP Server | Tools | Used by |
|---|---|---|
| **Data Inspection** | `inspect_file()`, `detect_schema()`, `profile_dataset()` | Schema Agent |
| **Data Quality** | `check_null_values()`, `detect_duplicates()`, `detect_invalid_values()`, `detect_outliers()` | Quality Agent |
| **Data Preparation** | `generate_sql()`, `generate_ingestion_config()`, `generate_documentation()` | Preparation Agent |

### 6.3 Why MCP is worth using here

- Tools are **reusable and independent** of the agents.
- You can add a new tool without changing agent code.
- Every MCP tool call shows up in the Langfuse trace (see Section 7.3).

---

## 7. Advanced Components: Queue, Live Progress, Observability

These three components turn the project from "a working app" into a **production-style, event-driven system**.

### 7.1 Asynchronous processing with Redis + Celery

**Problem:** an analysis can take from several seconds to a minute (LLM calls, big files). If the API waited for it, requests would time out, the server would block, and two users could not analyze at the same time.

**Solution:** a **job queue**.

1. The API only **enqueues** a job in Redis and answers immediately (`202 Accepted`).
2. One or more **Celery workers** take jobs from the queue and run the agents.
3. The system reports progress through events (Section 7.2) and a final callback.

```mermaid
flowchart LR
    API[FastAPI<br/>accepts request] -->|1. enqueue job| Q[(Redis Queue)]
    Q -->|2. job| W1[Worker 1]
    Q -->|2. job| W2[Worker 2]
    Q -->|2. job| W3[Worker 3]
    API -->|3. 202 Accepted<br/>run_id| Caller[Spring Boot]
```

**What this brings:**

| Benefit | Explanation |
|---|---|
| **Non-blocking** | The API replies in milliseconds, whatever the analysis time |
| **Parallelism** | Many sources are analyzed at the same time |
| **Scalability** | Add workers with `--scale worker=N`, with no code change |
| **Resilience** | A worker crash does not lose the job (late acknowledgement), and failed jobs are retried |
| **Back-pressure** | A traffic spike waits in the queue instead of crashing the system |

**Celery settings to use:**

| Setting | Value | Purpose |
|---|---|---|
| `acks_late` | `True` | Job is only removed from the queue when finished, so it is not lost if a worker dies |
| `max_retries` | 2 | Retry on temporary errors (for example an LLM timeout) |
| `task_time_limit` | 300 s | Kill a stuck run |
| `worker_concurrency` | 2 | Number of parallel runs per worker |

### 7.2 Live progress with Server-Sent Events (SSE)

**Problem:** with background jobs, the user does not know what is happening.

**Solution:** the backend **streams events to the browser** as the agents work.

**Why SSE and not WebSocket?** The data only flows one way (server to browser). SSE is simpler, works over plain HTTP, and the browser reconnects automatically. WebSocket (two-way) would be overkill here.

```mermaid
sequenceDiagram
    participant W as Celery Worker
    participant R as Redis Pub/Sub
    participant BE as Spring Boot
    participant FE as React Dashboard

    FE->>BE: GET /api/sources/42/events (opens SSE stream)
    W->>R: publish AGENT_STARTED schema
    R-->>BE: event
    BE-->>FE: SSE: Schema Agent started
    W->>R: publish AGENT_FINISHED schema
    R-->>BE: event
    BE-->>FE: SSE: Schema Agent done
    W->>R: publish AGENT_STARTED quality
    R-->>BE: event
    BE-->>FE: SSE: Quality Agent started
    Note over FE: Progress bar updates live
```

**Event types:**

| Event | Sent when |
|---|---|
| `RUN_QUEUED` | Job accepted into the queue |
| `RUN_STARTED` | A worker picked up the job |
| `AGENT_STARTED` | An agent begins (includes the agent name) |
| `AGENT_FINISHED` | An agent ends (includes duration) |
| `AGENT_FAILED` | An agent raised an error |
| `RUN_COMPLETED` | All agents done, results saved |
| `RUN_FAILED` | The run ended in an error |

**Event payload example:**

```json
{
  "run_id": 17,
  "source_id": 42,
  "event": "AGENT_FINISHED",
  "agent": "quality",
  "step": 2,
  "total_steps": 4,
  "duration_ms": 1830,
  "timestamp": "2026-11-28T22:10:05Z"
}
```

**Frontend behaviour:**

- The browser opens the stream with `new EventSource('/api/sources/42/events')`.
- The dashboard shows a stepper (Schema, Quality, Readiness, Preparation) that updates live.
- On `RUN_COMPLETED`, the page loads the report automatically.
- If the connection drops, `EventSource` reconnects. On reconnect, the backend first sends the **current status**, so no state is lost.

### 7.3 Observability with Langfuse

**Problem:** AI agents are hard to debug. When a result is wrong or slow, you need to know which agent, which LLM call and which tool caused it.

**Solution:** **Langfuse** records a **trace** for every run, with nested **spans** for agents, LLM calls and MCP tool calls.

```mermaid
flowchart TD
    T["Trace: run 17 / transactions.csv<br/>total 9.4 s"]
    T --> A1["Span: Schema Agent 2.1 s"]
    T --> A2["Span: Quality Agent 3.5 s"]
    T --> A3["Span: Readiness Agent 0.9 s"]
    T --> A4["Span: Preparation Agent 2.9 s"]

    A1 --> A1a["Tool: detect_schema"]
    A1 --> A1b["LLM call: describe dataset<br/>450 tokens"]

    A2 --> A2a["Tool: check_null_values"]
    A2 --> A2b["Tool: detect_duplicates"]
    A2 --> A2c["LLM call: explain issues<br/>620 tokens"]

    A3 --> A3a["LLM call: explain score"]

    A4 --> A4a["Tool: generate_sql"]
    A4 --> A4b["Tool: generate_documentation"]
    A4 --> A4c["LLM call: write docs<br/>900 tokens"]
```

**What you can show in the demo:**

| Feature | Value |
|---|---|
| **Trace tree** | The full path of a run, step by step |
| **Latency per step** | Which agent is the slowest |
| **Token usage and cost** | How much each run consumed |
| **Errors** | Exactly where a failure happened |
| **Inputs and outputs** | The prompt and answer of every LLM call |
| **Run comparison** | Compare a clean and a dirty dataset run |

**How it is integrated:**

- Python Langfuse SDK in the agent service.
- A Langfuse **callback handler** is attached to the LangGraph run, so agent and LLM calls are traced automatically.
- MCP tool calls are wrapped with an `@observe` decorator to appear as child spans.
- The `trace_id` is stored in the `analysis_run` table, and the dashboard shows an **"Open trace"** link.

**Deployment options:**

| Option | Pros | Cons |
|---|---|---|
| **Langfuse Cloud** (free tier) | Zero setup | Needs internet, data leaves your machine |
| **Self-hosted** (Docker) | Fully local and private | Recent versions need several extra containers. Check the official self-hosting docs |

> **Recommendation:** develop with Langfuse Cloud (fast), and use self-hosting only if your professor wants everything local. **Tracing must never break the pipeline.** If Langfuse is unreachable, the run continues normally.

### 7.4 Key design decisions (good for the "system design" slide)

| Decision | Choice | Reason |
|---|---|---|
| Sync vs async | **Asynchronous** (queue + workers) | Long-running AI jobs must not block the API |
| Request/response vs push | **Push (SSE)** for progress | Users see progress without polling |
| SSE vs WebSocket | **SSE** | One-way data, simpler, auto-reconnect |
| Message broker | **Redis** (queue and Pub/Sub in one tool) | Fewer moving parts than Kafka or RabbitMQ |
| Result delivery | **HTTP callback** to Spring Boot | Large results go straight to the owner of the database |
| Who owns the database | **Only Spring Boot** | Single owner of data, clear responsibilities |
| Facts vs text | **Code computes, LLM explains** | Reliable numbers |
| Failure handling | **Retries, time limits, FAILED state** | The system fails visibly and recoverably |
| Observability | **Traces for every run** | AI behaviour is inspectable and debuggable |

---

## 8. APIs

This project uses **several kinds of APIs**:

```mermaid
flowchart LR
    subgraph Built[APIs we BUILD]
        A1[1. Main REST API<br/>Spring Boot]
        A2[2. Agent API<br/>FastAPI]
        A6[3. SSE event stream<br/>Spring Boot]
    end
    subgraph Protocol[Protocols we IMPLEMENT]
        A3[4. MCP tool servers]
    end
    subgraph Used[APIs we CONSUME]
        A4[5. LLM API: Groq/Ollama]
        A5[6. External data-source API]
        A7[7. Langfuse API]
    end
```

### 8.1 Main REST API (Spring Boot, port 8080)

This is the API the frontend uses.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/sources/upload` | Upload a CSV or JSON file |
| `POST` | `/api/sources/from-api` | Register a source from an external REST API URL |
| `GET` | `/api/sources` | List all data sources |
| `GET` | `/api/sources/{id}` | Get one data source with its status |
| `POST` | `/api/sources/{id}/analyze` | Queue the agent analysis (returns `202 Accepted`) |
| `GET` | `/api/sources/{id}/events` | **SSE stream** of live progress events |
| `GET` | `/api/sources/{id}/status` | Current status (fallback if SSE is unavailable) |
| `GET` | `/api/sources/{id}/report` | Get schema, quality and readiness results |
| `GET` | `/api/sources/{id}/artifacts` | List generated artifacts |
| `GET` | `/api/artifacts/{id}/download` | Download one artifact |
| `POST` | `/api/sources/{id}/review` | Approve or reject (with a comment) |
| `GET` | `/api/sources/{id}/runs` | History of runs, with a Langfuse trace link |

**Internal endpoint (called only by the worker, not by the frontend):**

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/internal/runs/{run_id}/result` | Worker callback with the final results and artifacts |

**Example: queue an analysis**

```http
POST /api/sources/42/analyze

HTTP/1.1 202 Accepted
{
  "run_id": 17,
  "status": "QUEUED"
}
```

**Example: start from an external API**

```http
POST /api/sources/from-api
Content-Type: application/json

{
  "name": "Public users API",
  "url": "https://jsonplaceholder.typicode.com/users"
}
```

**Example: review decision**

```http
POST /api/sources/42/review
Content-Type: application/json

{
  "decision": "APPROVED",
  "comment": "Fix invalid dates in the pipeline before loading."
}
```

### 8.2 Agent API (FastAPI, port 8000)

Internal API called only by Spring Boot.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/agents/run` | **Enqueue** a run for a source. Returns `202` and a `run_id` immediately |
| `GET` | `/agents/runs/{run_id}` | Get run status and agent results |
| `GET` | `/agents/runs/{run_id}/log` | Get step-by-step execution log |
| `GET` | `/health` | Health check (also checks Redis connectivity) |

### 8.3 MCP servers (tool protocol)

Not REST: they speak the MCP protocol, but they are still an API surface (`list_tools`, `call_tool`). See [Section 6](#6-mcp-servers-agent-tools).

### 8.4 External APIs we consume

| API | Purpose |
|---|---|
| **Groq API** (or Ollama local HTTP API) | LLM calls from the agents |
| **User-provided REST API** | Data source to import and analyze (for example a public JSON API) |
| **Langfuse API** | Sending traces from the worker |

### 8.5 API documentation

- Spring Boot: **springdoc-openapi** gives Swagger UI at `/swagger-ui.html`
- FastAPI: built-in Swagger UI at `/docs`

Both are great for **live demos** and **screenshots in the presentation**.

---

## 9. Workflow

### 9.1 End-to-end workflow (asynchronous)

```mermaid
sequenceDiagram
    actor U as Data Engineer
    participant FE as React Dashboard
    participant BE as Spring Boot API
    participant DB as PostgreSQL
    participant ST as MinIO
    participant AG as FastAPI Agent API
    participant R as Redis
    participant W as Celery Worker
    participant MCP as MCP Servers
    participant LLM as LLM
    participant LF as Langfuse

    U->>FE: Upload transactions.csv
    FE->>BE: POST /api/sources/upload
    BE->>ST: Store the file
    BE->>DB: Create source (status = UPLOADED)
    BE-->>FE: source_id

    U->>FE: Click "Analyze"
    FE->>BE: POST /api/sources/{id}/analyze
    BE->>DB: Create run, status = QUEUED
    BE->>AG: POST /agents/run
    AG->>R: Enqueue job
    AG-->>BE: 202 Accepted run_id
    BE-->>FE: 202 Accepted run_id
    FE->>BE: GET /api/sources/{id}/events (open SSE stream)

    R->>W: Deliver job
    W->>R: Publish RUN_STARTED
    R-->>BE: event, status = ANALYZING
    BE-->>FE: SSE: run started

    loop For each agent (Schema, Quality, Readiness, Preparation)
        W->>R: Publish AGENT_STARTED
        R-->>BE: event
        BE-->>FE: SSE: agent started
        W->>MCP: Call tools
        MCP-->>W: Results
        W->>LLM: Explain and describe
        LLM-->>W: Text
        W->>LF: Send trace spans
        W->>R: Publish AGENT_FINISHED
        R-->>BE: event
        BE-->>FE: SSE: agent finished
    end

    W->>BE: POST /internal/runs/{id}/result
    BE->>ST: Save artifacts
    BE->>DB: Save results, status = AWAITING_REVIEW
    BE-->>FE: SSE: RUN_COMPLETED

    FE->>BE: GET /api/sources/{id}/report
    BE-->>FE: schema, quality, score, artifacts, trace link
    U->>FE: Approve or Reject
    FE->>BE: POST /api/sources/{id}/review
    BE->>DB: status = APPROVED or REJECTED
```

### 9.2 Source status lifecycle

```mermaid
stateDiagram-v2
    [*] --> UPLOADED
    UPLOADED --> QUEUED: user clicks Analyze
    QUEUED --> ANALYZING: worker picks up the job
    ANALYZING --> AWAITING_REVIEW: agents finish
    ANALYZING --> FAILED: error after retries
    ANALYZING --> QUEUED: temporary error, retry
    FAILED --> QUEUED: user retries
    AWAITING_REVIEW --> APPROVED: engineer approves
    AWAITING_REVIEW --> REJECTED: engineer rejects
    REJECTED --> QUEUED: re-analyze after fixes
    APPROVED --> [*]
```

### 9.3 Use case diagram

```mermaid
flowchart LR
    Eng([Data Engineer])
    Eng --- U1(Upload file)
    Eng --- U2(Import from API URL)
    Eng --- U3(Start analysis)
    Eng --- U9(Watch live progress)
    Eng --- U4(View schema and quality report)
    Eng --- U5(View readiness score)
    Eng --- U6(Download artifacts)
    Eng --- U7(Approve or reject)
    Eng --- U8(View run history and traces)
```

### 9.4 Workflow in plain words

1. The engineer uploads a file (or gives an API URL).
2. The system stores it and creates a record.
3. The engineer clicks Analyze. The job goes into the **queue** and the API answers right away.
4. The dashboard opens a **live stream** and shows the progress.
5. A **worker** picks up the job and runs the four agents one after the other. Every step is **traced**.
6. Results and generated files are saved by the backend.
7. The engineer reviews the report on the dashboard.
8. The engineer approves or rejects. The decision is stored with a comment.

---

## 10. Data Model

### 10.1 Entity-relationship diagram

```mermaid
erDiagram
    DATA_SOURCE ||--o{ ANALYSIS_RUN : has
    ANALYSIS_RUN ||--o{ AGENT_RESULT : contains
    ANALYSIS_RUN ||--o{ ARTIFACT : produces
    DATA_SOURCE ||--o{ REVIEW : receives

    DATA_SOURCE {
        bigint id PK
        string name
        string source_type "FILE or API"
        string original_url
        string storage_path
        string format "CSV or JSON"
        string status
        timestamp created_at
    }
    ANALYSIS_RUN {
        bigint id PK
        bigint source_id FK
        string status "QUEUED, ANALYZING, DONE, FAILED"
        string celery_task_id
        string langfuse_trace_id
        int attempt
        int readiness_score
        string readiness_status
        timestamp queued_at
        timestamp started_at
        timestamp finished_at
    }
    AGENT_RESULT {
        bigint id PK
        bigint run_id FK
        string agent_name
        jsonb output
        string status
        int duration_ms
    }
    ARTIFACT {
        bigint id PK
        bigint run_id FK
        string type "SQL, CONFIG, DICTIONARY, REPORT"
        string file_name
        string storage_path
    }
    REVIEW {
        bigint id PK
        bigint source_id FK
        string decision "APPROVED or REJECTED"
        string comment
        timestamp reviewed_at
    }
```

### 10.2 What goes where

| Data | Stored in |
|---|---|
| Source records, runs, agent results, reviews | **PostgreSQL** (agent output as `jsonb`) |
| Uploaded files and generated artifacts | **MinIO** |
| Waiting jobs and live events (temporary) | **Redis** |
| Detailed traces, prompts and token usage | **Langfuse** |

---

## 11. Readiness Score

A clear formula makes the score explainable. Each component is scored from 0 to 1, then weighted.

| Component | Weight | How it is computed |
|---|---|---|
| **Completeness** | 35% | 1 minus (missing cells / total cells) |
| **Uniqueness** | 20% | 1 minus (duplicate rows / total rows) |
| **Validity** | 30% | 1 minus (invalid values / total values checked) |
| **Schema consistency** | 15% | Share of columns with a single, consistent type |

```
readiness_score = round(100 * (0.35*completeness + 0.20*uniqueness
                              + 0.30*validity + 0.15*consistency))
```

| Score | Status | Meaning |
|---|---|---|
| 90 to 100 | `ready` | Can be integrated as is |
| 70 to 89 | `conditionally_ready` | Integrate after fixing listed issues |
| 0 to 69 | `not_ready` | Needs significant cleaning first |

> The LLM then **explains** the score and lists risks, but it does **not** calculate it.

---

## 12. Project Structure

```
dataonboard-ai/
├── docker-compose.yml
├── README.md
├── docs/
│   ├── architecture.md
│   └── diagrams/
│
├── frontend/                      # React
│   └── src/
│       ├── pages/                 # Upload, SourceList, Report, Review
│       ├── components/            # ScoreCard, QualityTable, ArtifactList, ProgressStepper
│       ├── hooks/                 # useRunEvents (EventSource / SSE)
│       └── api/                   # calls to Spring Boot
│
├── backend/                       # Spring Boot
│   └── src/main/java/.../
│       ├── controller/            # SourceController, ReviewController,
│       │                          # EventsController (SSE), InternalController
│       ├── service/               # SourceService, AgentClientService
│       ├── messaging/             # RedisEventSubscriber, SseEmitterRegistry
│       ├── repository/            # JPA repositories
│       ├── model/                 # entities and DTOs
│       └── config/                # MinIO, Redis, CORS, Swagger
│
├── agent-service/                 # Python
│   ├── app/
│   │   ├── main.py                # FastAPI app (enqueues jobs)
│   │   ├── celery_app.py          # Celery configuration
│   │   ├── tasks.py               # run_onboarding task (executed by workers)
│   │   ├── events.py              # publish progress events to Redis
│   │   ├── tracing.py             # Langfuse setup and callback handler
│   │   ├── orchestrator.py        # LangGraph graph
│   │   ├── state.py               # shared state
│   │   ├── llm.py                 # Groq/Ollama client
│   │   └── agents/
│   │       ├── schema_agent.py
│   │       ├── quality_agent.py
│   │       ├── readiness_agent.py
│   │       └── preparation_agent.py
│   └── requirements.txt
│
├── mcp-servers/                   # Python (FastMCP)
│   ├── inspection_server.py
│   ├── quality_server.py
│   └── preparation_server.py
│
└── sample-data/
    ├── transactions_clean.csv
    ├── transactions_dirty.csv     # with injected problems for the demo
    └── users.json
```

---

## 13. Tasks to Do (Roadmap)

Suggested plan: **8 phases**. Adjust the timing to your deadline.

### Phase 0: Setup and design

- [ ] Create the GitHub repo and branch rules
- [ ] Finalize architecture and diagrams (use this document)
- [ ] Write `docker-compose.yml` with PostgreSQL, MinIO and **Redis**
- [ ] Create sample datasets (clean and dirty versions)
- [ ] Get a Groq API key or install Ollama and a small model
- [ ] Create a Langfuse account (or start the self-hosted version) and get its keys

### Phase 1: Data and tools (MCP)

- [ ] Write Pandas functions: schema detection, profiling
- [ ] Write quality functions: nulls, duplicates, invalid dates, outliers
- [ ] Write generators: SQL DDL, ingestion config, documentation templates
- [ ] Wrap them in the **3 MCP servers**
- [ ] Test each tool on the sample datasets

### Phase 2: Agents and orchestrator

- [ ] Define the shared `OnboardingState`
- [ ] Implement the 4 agents (code for numbers, LLM for explanations)
- [ ] Build the LangGraph orchestrator with error handling
- [ ] Implement the readiness score formula
- [ ] Test the full pipeline from a command line

### Phase 3: Asynchronous processing (Redis + Celery)

- [ ] Configure Celery with Redis (`acks_late`, retries, time limit)
- [ ] Wrap the orchestrator in a Celery task (`run_onboarding`)
- [ ] Expose the **FastAPI Agent API** (`POST /agents/run` enqueues and returns `202`)
- [ ] Implement the `events.py` module that publishes progress events to Redis
- [ ] Add a `worker` service to Docker Compose and test `--scale worker=3`
- [ ] Test failure cases: worker crash, LLM timeout, retry then `FAILED`

### Phase 4: Observability (Langfuse)

- [ ] Integrate the Langfuse callback handler into the LangGraph run
- [ ] Wrap MCP tool calls with `@observe` so they appear as spans
- [ ] Store the `trace_id` in the run record
- [ ] Make sure tracing failures never stop the pipeline
- [ ] Explore the Langfuse dashboard and prepare screenshots

### Phase 5: Main backend (Spring Boot)

- [ ] Create entities and the PostgreSQL schema
- [ ] Implement file upload with MinIO storage
- [ ] Implement `/from-api` import (fetch external JSON, store as a source)
- [ ] Implement the client that calls the Agent API
- [ ] Implement the Redis subscriber that updates statuses
- [ ] Implement the **SSE endpoint** (`/events`) using `SseEmitter`
- [ ] Implement the internal result callback, report, artifacts and review endpoints
- [ ] Add Swagger documentation and basic validation

### Phase 6: Frontend (React)

- [ ] Upload page with file picker and API URL form
- [ ] Source list with status badges
- [ ] **Live progress stepper** using `EventSource` (the `useRunEvents` hook)
- [ ] Report page: schema table, quality summary, readiness score
- [ ] Artifacts section with download buttons
- [ ] Approve and reject buttons with a comment box
- [ ] Run history view with an "Open trace" link to Langfuse

### Phase 7: Integration and testing

- [ ] End-to-end test with a clean dataset (expect a high score)
- [ ] End-to-end test with a dirty dataset (expect issues and a lower score)
- [ ] Submit several files at once and check parallel processing
- [ ] Test error cases: bad file, unreachable API URL, LLM failure, Redis restart, SSE reconnect
- [ ] Fix bugs and polish the UI

### Phase 8: Documentation and presentation

- [ ] Export diagrams as images
- [ ] Take screenshots (Swagger UI, live dashboard, report, Langfuse trace)
- [ ] Write the final report
- [ ] Prepare slides and rehearse the live demo
- [ ] Prepare a backup video of the demo in case of network problems

### Suggested team split (for a team of 3 to 4)

| Member | Focus |
|---|---|
| Member 1 | MCP servers and data logic (Phase 1), Langfuse (Phase 4) |
| Member 2 | Agents, orchestrator, Celery and Redis (Phases 2 and 3) |
| Member 3 | Spring Boot backend, database and SSE (Phase 5) |
| Member 4 | React frontend, documentation and presentation (Phases 6 and 8) |

---

## 14. Diagrams for the Presentation

Each diagram below is already in this document as Mermaid code. Paste it into [mermaid.live](https://mermaid.live) to export PNG or SVG.

| # | Diagram | Section | What it explains |
|---|---|---|---|
| 1 | High-level architecture | 3.1 | The whole system at a glance |
| 2 | Component and protocol diagram | 3.4 | Which part talks to which, and how |
| 3 | Deployment view | 3.5 | The containers and how they scale |
| 4 | Agent pipeline | 5.1 | The orchestrator and the four agents |
| 5 | MCP sequence diagram | 6.1 | How agents discover and call tools |
| 6 | Queue and workers | 7.1 | Asynchronous processing |
| 7 | SSE live events | 7.2 | How the dashboard gets live progress |
| 8 | Langfuse trace tree | 7.3 | Observability of a run |
| 9 | API overview | 8 | Which APIs we build and which we consume |
| 10 | End-to-end sequence diagram | 9.1 | The complete workflow step by step |
| 11 | Status state diagram | 9.2 | Lifecycle of a data source |
| 12 | Use case diagram | 9.3 | What the user can do |
| 13 | ER diagram | 10.1 | Database design |

**Suggested slide order:**

1. Problem and motivation
2. Solution overview and goals
3. Architecture (diagram 1)
4. Components and protocols (diagram 2)
5. Agents and orchestrator (diagram 4)
6. MCP tools (diagram 5)
7. **Why asynchronous?** Queue and workers (diagram 6)
8. **Live progress** with SSE (diagram 7)
9. **Observability** with Langfuse (diagram 8, plus a trace screenshot)
10. APIs (diagram 9, plus a Swagger screenshot)
11. Workflow (diagrams 10 and 11)
12. Data model (diagram 13)
13. Key design decisions (table in Section 7.4)
14. Readiness score formula
15. Live demo
16. Results, limits and future work

---

## 15. Demo Scenario

1. Show the **dirty** `transactions_dirty.csv` (with missing `customer_id` values, duplicate rows and bad dates).
2. Upload it through the dashboard and click **Analyze**. The API replies instantly.
3. Watch the **live progress stepper** move through the four agents.
4. Open the report: schema, quality issues, score (for example **74/100, conditionally ready**).
5. Open the **Langfuse trace** for that run: show the span tree, the latency per agent and the token usage.
6. Download the generated SQL and the data dictionary.
7. **Reject** with the comment "Fix dates first".
8. **Parallel demo:** submit three files at once with `--scale worker=3` and show them being processed in parallel.
9. Upload `transactions_clean.csv`, show the high score (for example **96/100, ready**), then **Approve**.
10. Show **Swagger UI** to prove the APIs.
11. Bonus: import a public JSON API URL as a source.
12. Bonus: stop a worker mid-run (`docker compose stop worker`) and show that the job is retried.

---

## 16. Risks and Simplifications

| Risk | Mitigation |
|---|---|
| LLM gives wrong numbers | Numbers come from code. The LLM only writes text |
| LLM is slow or unavailable | Timeout, Celery retry, and fall back to template text |
| Large files | Limit upload size (for example 50 MB) and profile a sample |
| Redis goes down | Health check shows the problem. Jobs already queued survive a restart if Redis persistence is on (AOF) |
| Worker crashes mid-run | `acks_late` returns the job to the queue and it is retried |
| SSE connection drops | `EventSource` reconnects, and the backend sends the current status first. A `/status` endpoint is the fallback |
| Duplicate processing after a retry | The task is idempotent: a re-run overwrites the results of the same `run_id` |
| Langfuse unreachable | Tracing errors are caught and ignored, and the pipeline continues |
| Scope too big | Finish the MVP first (Phases 0 to 2, 5 and 6), then add Phases 3 and 4 |
| Network failure during demo | Use Ollama and (if possible) self-hosted Langfuse locally, and record a backup video |

### Suggested build order if time is short

1. Core pipeline (Phases 1 and 2)
2. Backend and frontend with a synchronous call (Phases 5 and 6, basic version)
3. Add the queue (Phase 3), then SSE
4. Add Langfuse (Phase 4)

This way you always have a working demo, and each advanced component is an upgrade rather than a risk.

### Future work (mention it, but do not build it)

- Database sources (PostgreSQL) and automatic discovery
- Data lineage generation and a data catalog
- ML-based anomaly detection
- Authentication and multiple user roles
- Metrics dashboards (Prometheus and Grafana)
- The alternative idea: onboarding a GitHub repository into a ready-to-run environment

---

## Summary

**DataOnboard AI** takes a data source (file or API) and processes it through four specialized agents coordinated by a LangGraph orchestrator. The agents use MCP tools for the real work. The analysis runs **asynchronously** in **Celery workers** fed by a **Redis queue**. The dashboard shows **live progress through SSE**, and every run is **traced in Langfuse**. The result is a readiness score and ready-to-use artifacts, which a human approves. The system exposes a Spring Boot REST API, a FastAPI agent API and an SSE stream, and it consumes LLM, Langfuse and external data APIs. This gives the professor the **multi-agent design, the APIs, an event-driven system design and the diagrams** required.
