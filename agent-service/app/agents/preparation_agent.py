"""Preparation Agent: generates the integration artifacts.

Code (MCP Data Preparation tools): SQL, ingestion config, documentation templates.
LLM: integration notes written into the documentation.

Artifacts: schema.json, create_table.sql, ingestion_config.json, data_dictionary.md, quality_report.md
"""
from __future__ import annotations

import json
from typing import Any

from .. import llm
from ..mcp_client import ToolBox

NAME = "preparation"


def _artifact(type_: str, file_name: str, content: str, content_type: str) -> dict[str, Any]:
    return {"type": type_, "file_name": file_name, "content_type": content_type,
            "size_bytes": len(content.encode("utf-8")), "content": content}


async def run(state: dict[str, Any]) -> dict[str, Any]:
    schema, quality, readiness = state["schema"], state["quality"], state["readiness"]
    profile = state.get("profile") or {}
    source = {
        "name": state.get("source_name"),
        "type": state.get("source_type", "FILE"),
        "location": state.get("file_path"),
        "delimiter": schema.get("delimiter") or ",",
    }
    # keep the payloads sent to the tools small: only what the generators need
    quality_in = {k: quality[k] for k in ("nulls", "duplicates", "invalid", "outliers", "categories")}

    fallback = {
        "usage_notes": (
            "Load the file into the staging table first, then run the cleaning INSERT from create_table.sql. "
            "Invalid values are converted to NULL and duplicate rows are dropped. "
            "Review the issues listed above before scheduling regular loads."
        )
    }
    notes = await llm.complete_json(
        task=(
            "Write short integration notes for the engineer who will load this dataset with the generated "
            "staging table, cleaning SQL and ingestion config. Return JSON with key "
            '"usage_notes" (one paragraph, 3-5 sentences, practical steps and cautions).'
        ),
        facts={"table": schema.get("file_name"), "primary_key": schema.get("primary_key"),
               "readiness_score": readiness["readiness_score"], "status": readiness["status"],
               "recommendations": readiness["recommendations"]},
        fallback=fallback,
        name="llm:write_docs",
    )
    narrative = {
        "dataset_description": schema.get("description"),
        "column_descriptions": schema.get("column_descriptions"),
        "quality_summary": quality.get("summary"),
        "readiness_explanation": readiness.get("explanation"),
        "usage_notes": notes["usage_notes"],
    }

    async with ToolBox("preparation") as tools:
        sql = await tools.call("generate_sql", schema=schema, quality=quality_in)
        config = await tools.call("generate_ingestion_config", schema=schema, quality=quality_in, source=source)
        docs = await tools.call("generate_documentation", schema=schema, quality=quality_in,
                                readiness=readiness, profile=profile, narrative=narrative)

    schema_doc = {
        "name": schema.get("file_name"),
        "table": sql["table_name"],
        "description": schema.get("description"),
        "primary_key": schema.get("primary_key"),
        "row_count": schema.get("row_count"),
        "columns": [
            {"name": c["name"], "sql_name": c["sql_name"], "type": c["type"], "nullable": c["nullable"],
             "candidate_key": c["candidate_key"],
             "description": (schema.get("column_descriptions") or {}).get(c["name"])}
            for c in schema["columns"]
        ],
    }
    artifacts = [
        _artifact("SCHEMA", "schema.json", json.dumps(schema_doc, indent=2), "application/json"),
        _artifact("SQL", "create_table.sql", sql["sql"], "application/sql"),
        _artifact("CONFIG", "ingestion_config.json", json.dumps(config, indent=2), "application/json"),
        _artifact("DICTIONARY", "data_dictionary.md", docs["data_dictionary"], "text/markdown"),
        _artifact("REPORT", "quality_report.md", docs["quality_report"], "text/markdown"),
    ]
    return {"artifacts": artifacts, "_tool_calls": tools.calls, "_text_source": notes["_source"]}
