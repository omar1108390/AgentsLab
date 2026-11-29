"""Quality Agent: finds data problems.

Code (MCP Data Quality tools): missing values, duplicates, invalid values, outliers,
inconsistent categories. LLM: explains the issues in readable sentences.
"""
from __future__ import annotations

from typing import Any

from .. import llm
from ..mcp_client import ToolBox

NAME = "quality"


def quality_status(q: dict) -> str:
    rows = max(q["duplicates"]["total_rows"], 1)
    problems = (q["nulls"]["missing_cells"] + q["duplicates"]["duplicate_rows"]
                + q["invalid"]["invalid_values"] + q["categories"]["affected_values"])
    if problems == 0 and q["outliers"]["total_outliers"] == 0:
        return "good"
    if (q["nulls"]["missing_pct"] > 10 or q["duplicates"]["duplicate_pct"] > 10
            or q["invalid"]["invalid_values"] / rows > 0.1):
        return "poor"
    return "needs_attention"


def _issue_lines(q: dict) -> list[str]:
    lines = []
    for col, v in q["nulls"]["columns"].items():
        lines.append(f"{v['missing']} missing values in '{col}' ({v['pct']}%)")
    if q["duplicates"]["duplicate_rows"]:
        lines.append(f"{q['duplicates']['duplicate_rows']} exact duplicate rows ({q['duplicates']['duplicate_pct']}%)")
    for col, n in q["duplicates"].get("duplicate_keys", {}).items():
        if n:
            lines.append(f"{n} conflicting rows share the same '{col}'")
    for col, v in q["invalid"]["columns"].items():
        ex = ", ".join(f"'{e}'" for e in v["examples"][:3])
        kind = "email" if v.get("rule") == "email_format" else v["type"]
        lines.append(f"{v['invalid']} invalid {kind} values in '{col}' (e.g. {ex})")
    for col, v in q["outliers"]["columns"].items():
        lines.append(f"{v['count']} extreme values in '{col}' (outside {v['lower_bound']} to {v['upper_bound']})")
    for col, v in q["categories"]["columns"].items():
        lines.append(f"{v['affected_rows']} values in '{col}' use a different spelling "
                     f"({', '.join('/'.join(s) for s in list(v['variants'].values())[:3])})")
    return lines


async def run(state: dict[str, Any]) -> dict[str, Any]:
    path = state["file_path"]
    schema = state["schema"]
    lite_schema = {"columns": [{k: c[k] for k in ("name", "sql_name", "type", "candidate_key")}
                               for c in schema["columns"]]}
    keys = [schema["primary_key"]] if schema.get("primary_key") else []
    async with ToolBox("quality") as tools:
        q = {
            "nulls": await tools.call("check_null_values", file_path=path),
            "duplicates": await tools.call("detect_duplicates", file_path=path, key_columns=keys),
            "invalid": await tools.call("detect_invalid_values", file_path=path, schema=lite_schema),
            "outliers": await tools.call("detect_outliers", file_path=path, schema=lite_schema),
            "categories": await tools.call("detect_inconsistent_categories", file_path=path, schema=lite_schema),
        }

    q["quality_status"] = quality_status(q)
    # headline numbers (same shape as the project spec)
    q["missing_values"] = q["nulls"]["missing_cells"]
    q["duplicate_rows"] = q["duplicates"]["duplicate_rows"]
    q["invalid_values"] = q["invalid"]["invalid_values"]
    q["invalid_dates"] = q["invalid"]["invalid_dates"]
    q["outlier_counts"] = {c: v["count"] for c, v in q["outliers"]["columns"].items()}
    q["issues"] = _issue_lines(q)

    fallback = {
        "summary": ("No quality problems were found." if not q["issues"] else
                    f"Quality status: {q['quality_status']}. Found {len(q['issues'])} issue(s): "
                    + "; ".join(q["issues"][:5]) + "."),
        "issue_explanations": q["issues"],
    }
    text = await llm.complete_json(
        task=(
            "Explain these data quality findings to a data engineer. Return JSON with keys: "
            '"summary" (3-4 sentences: overall quality and the most important problems) and '
            '"issue_explanations" (list of strings: one sentence per issue explaining why it matters '
            "for loading the data; keep the numbers exactly as given)."
        ),
        facts={"row_count": schema["row_count"], "quality_status": q["quality_status"], "issues": q["issues"]},
        fallback=fallback,
        name="llm:explain_quality",
    )
    q["summary"] = text["summary"]
    q["issue_explanations"] = text["issue_explanations"]
    q["text_source"] = text["_source"]
    return {"quality": q, "_tool_calls": tools.calls}
