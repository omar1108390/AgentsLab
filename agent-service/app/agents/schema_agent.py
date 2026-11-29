"""Schema Agent: understands the dataset's structure.

Code (MCP Data Inspection tools): file facts, types, keys, statistics.
LLM: a plain-language description of the dataset and of each column.
"""
from __future__ import annotations

from typing import Any

from .. import llm
from ..mcp_client import ToolBox

NAME = "schema"


def _fallback_text(schema: dict, profile: dict) -> dict[str, Any]:
    cols = schema["columns"]
    names = ", ".join(c["name"] for c in cols[:8]) + (", ..." if len(cols) > 8 else "")
    desc = (f"Dataset '{schema['file_name']}' with {schema['row_count']} rows and "
            f"{schema['column_count']} columns ({names}).")
    if schema.get("primary_key"):
        desc += f" Each record is identified by '{schema['primary_key']}'."
    prof = {p["name"]: p for p in profile.get("columns", [])}
    col_desc = {}
    for c in cols:
        p = prof.get(c["name"], {})
        text = f"{c['type'].capitalize()} column"
        if c["candidate_key"]:
            text += ", unique identifier"
        if "min" in p:
            text += f", ranging from {p['min']} to {p['max']}"
        elif p.get("top_values") and p.get("distinct", 99) <= 10:
            text += ", values: " + ", ".join(t["value"] for t in p["top_values"])
        col_desc[c["name"]] = text + "."
    return {"description": desc, "column_descriptions": col_desc}


async def run(state: dict[str, Any]) -> dict[str, Any]:
    path = state["file_path"]
    async with ToolBox("inspection") as tools:
        file_info = await tools.call("inspect_file", file_path=path)
        schema = await tools.call("detect_schema", file_path=path)
        profile = await tools.call("profile_dataset", file_path=path)

    schema["file_name"] = state.get("source_name") or schema["file_name"]
    schema["size_bytes"] = file_info["size_bytes"]
    schema["delimiter"] = file_info.get("delimiter")
    fallback = _fallback_text(schema, profile)
    facts = {
        "file_name": schema["file_name"],
        "row_count": schema["row_count"],
        "primary_key": schema["primary_key"],
        "columns": [
            {k: c[k] for k in ("name", "type", "nullable", "candidate_key")}
            | {k: p.get(k) for k in ("distinct", "min", "max", "top_values", "sample_values") if p.get(k) is not None}
            for c, p in zip(schema["columns"], profile["columns"])
        ],
        "preview": file_info["preview"][:3],
    }
    text = await llm.complete_json(
        task=(
            "Describe this dataset for a data catalog. Return JSON with keys: "
            '"description" (2-3 sentences: what the data is about and what one row represents) and '
            '"column_descriptions" (object: column name -> one short sentence on its business meaning).'
        ),
        facts=facts,
        fallback=fallback,
        name="llm:describe_dataset",
    )
    schema["description"] = text["description"]
    schema["column_descriptions"] = text["column_descriptions"]
    schema["text_source"] = text["_source"]
    return {"schema": schema, "profile": profile, "_tool_calls": tools.calls}
