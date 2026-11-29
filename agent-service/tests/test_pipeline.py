"""Full pipeline through real MCP servers (spawned over stdio). LLM disabled: template text."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app import config, llm
from app.events import EventPublisher
from app.orchestrator import run_pipeline
from app.state import new_state

SAMPLES = Path(__file__).resolve().parents[2] / "sample-data"


@pytest.fixture(autouse=True)
def no_llm_no_mcp_urls(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "none")
    monkeypatch.setattr(config, "MCP_URLS", {"inspection": None, "quality": None, "preparation": None})


def run(path: str):
    publisher = EventPublisher("test", "test")
    final = asyncio.run(run_pipeline(new_state("test", "test", path), publisher))
    return final, [e["event"] for e in publisher.history]


@pytest.mark.skipif(not (SAMPLES / "transactions_dirty.csv").exists(), reason="run sample-data/generate.py")
def test_dirty_dataset_end_to_end():
    final, events = run(str(SAMPLES / "transactions_dirty.csv"))
    assert final["status"] == "DONE", final["errors"]
    assert events == ["AGENT_STARTED", "AGENT_FINISHED"] * 4
    r = final["readiness"]
    assert r["status"] == "conditionally_ready" and r["issues"]
    assert {a["file_name"] for a in final["artifacts"]} == {
        "schema.json", "create_table.sql", "ingestion_config.json", "data_dictionary.md", "quality_report.md"}
    assert [a["agent_name"] for a in final["agent_results"]] == ["schema", "quality", "readiness", "preparation"]


def test_bad_file_fails_cleanly(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    final, events = run(str(bad))
    assert final["status"] == "FAILED"
    assert events == ["AGENT_STARTED", "AGENT_FAILED"]
    assert final["errors"][0]["agent"] == "schema" and "JSON" in final["errors"][0]["error"]


def test_llm_failure_falls_back_to_template(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "invalid")
    monkeypatch.setattr(config, "GROQ_URL", "http://127.0.0.1:9/unreachable")
    out = asyncio.run(llm.complete_json("task", {"x": 1}, {"summary": "fallback"}))
    assert out == {"summary": "fallback", "_source": "template"}
