"""Langfuse tracing. Rule: tracing must NEVER break the pipeline.

- `traced(name, as_type)` decorates agents / LLM calls / tool calls.
- `span(name, as_type, input)` is a context manager for dynamic names (one span per MCP tool).
- When Langfuse keys are missing, or the SDK fails, everything becomes a no-op.
"""
from __future__ import annotations

import contextlib
import functools
import logging
from typing import Any, Callable, Iterator

from . import config

log = logging.getLogger(__name__)
_client = None

if config.TRACING_ENABLED:
    try:
        from langfuse import Langfuse, observe as _observe, propagate_attributes as _propagate

        _client = Langfuse(
            public_key=config.LANGFUSE_PUBLIC_KEY,
            secret_key=config.LANGFUSE_SECRET_KEY,
            host=config.LANGFUSE_HOST,
            timeout=5,  # seconds: a slow Langfuse must not slow the runs down
        )
    except Exception as exc:  # pragma: no cover - depends on environment
        log.warning("Langfuse disabled: %s", exc)
        _client = None


def enabled() -> bool:
    return _client is not None


def traced(name: str, as_type: str = "span") -> Callable:
    """Decorator: record the function as a Langfuse observation (no-op when disabled)."""

    def decorator(fn: Callable) -> Callable:
        if _client is None:
            return fn
        try:
            return _observe(name=name, as_type=as_type)(fn)
        except Exception as exc:  # pragma: no cover
            log.warning("tracing decorator failed for %s: %s", name, exc)
            return fn

    return decorator


@contextlib.contextmanager
def span(name: str, as_type: str = "span", input: Any = None) -> Iterator[Any]:
    """Context manager for a child observation. Yields the observation or None."""
    if _client is None:
        yield None
        return
    try:
        cm = _client.start_as_current_observation(name=name, as_type=as_type, input=input)
        obs = cm.__enter__()
    except Exception as exc:
        log.warning("tracing span %s failed: %s", name, exc)
        yield None
        return
    try:
        yield obs
    except BaseException as exc:
        _safe(lambda: obs.update(level="ERROR", status_message=str(exc)[:500]))
        cm.__exit__(type(exc), exc, exc.__traceback__)
        raise
    else:
        _safe(lambda: cm.__exit__(None, None, None))


@contextlib.contextmanager
def trace_attributes(**attrs: Any) -> Iterator[None]:
    """Set trace name / session / tags / metadata for everything created inside."""
    if _client is None:
        yield
        return
    try:
        cm = _propagate(**attrs)
        cm.__enter__()
    except Exception as exc:
        log.warning("tracing attributes failed: %s", exc)
        yield
        return
    try:
        yield
    finally:
        _safe(lambda: cm.__exit__(None, None, None))


def _safe(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except Exception as exc:
        log.debug("tracing call ignored: %s", exc)
        return None


def update_observation(obs: Any, **kwargs: Any) -> None:
    if obs is not None:
        _safe(lambda: obs.update(**kwargs))


def update_current(**kwargs: Any) -> None:
    """Update the current span (output, metadata, level...)."""
    if _client is not None:
        _safe(lambda: _client.update_current_span(**kwargs))


def update_generation(**kwargs: Any) -> None:
    """Update the current LLM generation (model, usage_details, output...)."""
    if _client is not None:
        _safe(lambda: _client.update_current_generation(**kwargs))


def current_trace() -> tuple[str | None, str | None]:
    """(trace_id, trace_url) of the active trace, or (None, None)."""
    if _client is None:
        return None, None
    trace_id = _safe(_client.get_current_trace_id)
    if not trace_id:
        return None, None
    if config.LANGFUSE_PROJECT_ID:  # no network call needed
        return trace_id, f"{config.LANGFUSE_HOST.rstrip('/')}/project/{config.LANGFUSE_PROJECT_ID}/traces/{trace_id}"
    return trace_id, _safe(lambda: _client.get_trace_url(trace_id=trace_id))


def flush() -> None:
    if _client is not None:
        _safe(_client.flush)
