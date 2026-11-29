"""All settings come from environment variables (see .env.example)."""
from __future__ import annotations

import os
from pathlib import Path


def _load_dotenv() -> None:
    """Minimal .env loader (repo root or agent-service/), so local runs need no extra package."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[1] / ".env", here.parents[2] / ".env"):
        if candidate.is_file():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


# --- Redis / Celery
REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
EVENTS_CHANNEL = env("EVENTS_CHANNEL", "dataonboard:events")
RUN_TTL_SECONDS = int(env("RUN_TTL_SECONDS", str(7 * 24 * 3600)))
TASK_TIME_LIMIT = int(env("TASK_TIME_LIMIT", "300"))
TASK_MAX_RETRIES = int(env("TASK_MAX_RETRIES", "2"))
WORKER_CONCURRENCY = int(env("WORKER_CONCURRENCY", "2"))

# --- Spring Boot callback (unset = no callback, e.g. CLI runs)
BACKEND_URL = env("BACKEND_URL")
INTERNAL_API_TOKEN = env("INTERNAL_API_TOKEN", "change-me")

# --- LLM: "groq", "ollama" or "none" (template text only)
LLM_PROVIDER = (env("LLM_PROVIDER", "none") or "none").lower()
LLM_MODEL = env("LLM_MODEL")
LLM_TIMEOUT = float(env("LLM_TIMEOUT", "45"))
GROQ_API_KEY = env("GROQ_API_KEY")
GROQ_URL = env("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions")
OLLAMA_URL = env("OLLAMA_URL", "http://localhost:11434")

# --- MCP servers: an http URL, or unset to spawn the server script over stdio
MCP_SERVERS_DIR = Path(env("MCP_SERVERS_DIR", str(Path(__file__).resolve().parents[2] / "mcp-servers")))
MCP_URLS = {
    "inspection": env("MCP_INSPECTION_URL"),
    "quality": env("MCP_QUALITY_URL"),
    "preparation": env("MCP_PREPARATION_URL"),
}
MCP_TIMEOUT = float(env("MCP_TIMEOUT", "120"))

# --- Langfuse (tracing is enabled only when both keys are set)
LANGFUSE_PUBLIC_KEY = env("LANGFUSE_PUBLIC_KEY")
LANGFUSE_SECRET_KEY = env("LANGFUSE_SECRET_KEY")
LANGFUSE_HOST = env("LANGFUSE_HOST", "https://cloud.langfuse.com")
LANGFUSE_PROJECT_ID = env("LANGFUSE_PROJECT_ID")  # optional: builds trace links without an API call
TRACING_ENABLED = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY) and env("TRACING", "on") != "off"
