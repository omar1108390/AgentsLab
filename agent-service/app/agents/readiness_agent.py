"""Readiness Agent: decides if the data is ready to integrate.

The score is computed by a fixed formula (reproducible, testable). The LLM only explains it.

    readiness_score = round(100 * (0.35*completeness + 0.20*uniqueness
                                  + 0.30*validity + 0.15*consistency))
"""
from __future__ import annotations

from typing import Any

from .. import llm

NAME = "readiness"
WEIGHTS = {"completeness": 0.35, "uniqueness": 0.20, "validity": 0.30, "consistency": 0.15}


def status_for(score: int) -> str:
    if score >= 90:
        return "ready"
    if score >= 70:
        return "conditionally_ready"
    return "not_ready"


def compute_readiness(schema: dict, quality: dict) -> dict[str, Any]:
    """Pure function: components, score and status from the Schema and Quality results."""
    total_cells = quality["nulls"]["total_cells"]
    rows = quality["duplicates"]["total_rows"]
    checked = quality["invalid"]["total_values_checked"]
    invalid = quality["invalid"]["invalid_values"] + quality["categories"]["affected_values"]
    cols = schema["columns"]
    inconsistent_cols = set(quality["invalid"]["columns"]) | set(quality["categories"]["columns"])

    components = {
        "completeness": 1 - quality["nulls"]["missing_cells"] / total_cells if total_cells else 1.0,
        "uniqueness": 1 - quality["duplicates"]["duplicate_rows"] / rows if rows else 1.0,
        "validity": 1 - invalid / checked if checked else 1.0,
        "consistency": sum(1 for c in cols if c["name"] not in inconsistent_cols) / len(cols) if cols else 1.0,
    }
    components = {k: max(0.0, min(1.0, v)) for k, v in components.items()}
    score = round(100 * sum(WEIGHTS[k] * v for k, v in components.items()))
    return {
        "readiness_score": int(score),
        "status": status_for(score),
        "components": {k: {"score": round(v, 4), "weight": WEIGHTS[k]} for k, v in components.items()},
    }


def issues_and_fixes(schema: dict, quality: dict) -> tuple[list[str], list[str]]:
    issues, fixes = [], []
    rows = max(quality["duplicates"]["total_rows"], 1)
    for col, v in quality["nulls"]["columns"].items():
        issues.append(f"Missing values in {col} ({v['pct']}%)")
        c = next((c for c in schema["columns"] if c["name"] == col), None)
        if c and (c["sql_name"].endswith("_id") or c["sql_name"] == "id"):
            fixes.append(f"Fill or reject rows with missing {col} (it looks like a reference to another table)")
        elif v["pct"] >= 50:
            fixes.append(f"Check whether {col} should be loaded at all ({v['pct']}% empty)")
        else:
            fixes.append(f"Decide a default or keep NULL for missing {col}")
    if quality["duplicates"]["duplicate_rows"]:
        n = quality["duplicates"]["duplicate_rows"]
        issues.append(f"{n} duplicate rows ({round(100 * n / rows, 2)}%)")
        key = schema.get("primary_key")
        fixes.append(f"Deduplicate on {key} before loading" if key else "Drop exact duplicate rows before loading")
    for col, v in quality["invalid"]["columns"].items():
        kind = ("dates" if v["type"] in ("date", "datetime")
                else "email addresses" if v.get("rule") == "email_format" else f"{v['type']} values")
        issues.append(f"{v['invalid']} invalid {kind} in {col}")
        if v.get("rule") == "email_format":  # text column: the SQL keeps the value as is
            fixes.append(f"Correct the invalid {kind} in {col} at the source (they are loaded unchanged)")
        else:
            fixes.append(f"Fix or set to NULL the invalid {kind} in {col} (the generated SQL loads them as NULL)")
    for col, v in quality["outliers"]["columns"].items():
        issues.append(f"{v['count']} outliers in {col} (above {v['upper_bound']} or below {v['lower_bound']})")
        fixes.append(f"Confirm with the data owner whether the extreme {col} values are real")
    for col, v in quality["categories"]["columns"].items():
        issues.append(f"Inconsistent spelling in {col} ({v['affected_rows']} values)")
        fixes.append(f"Normalise the case of {col} values (done by the generated SQL)")
    if not schema.get("primary_key"):
        issues.append("No unique key column was found")
        fixes.append("Agree on a business key or add a surrogate key")
    return issues, fixes


async def run(state: dict[str, Any]) -> dict[str, Any]:
    schema, quality = state["schema"], state["quality"]
    result = compute_readiness(schema, quality)
    issues, fixes = issues_and_fixes(schema, quality)
    result["issues"] = issues
    result["recommendations"] = fixes

    comp = ", ".join(f"{k} {v['score'] * 100:.1f}%" for k, v in result["components"].items())
    fallback = {
        "explanation": (
            f"The dataset scores {result['readiness_score']}/100 ({result['status'].replace('_', ' ')}). "
            f"Component scores: {comp}. "
            + ("No blocking issue was found." if not issues else f"Main issues: {'; '.join(issues[:3])}.")
        ),
        "risks": [],
    }
    text = await llm.complete_json(
        task=(
            "Explain this readiness score to the engineer who must approve or reject the dataset. "
            "The score was computed with the formula 0.35*completeness + 0.20*uniqueness + 0.30*validity + "
            "0.15*consistency. Return JSON with keys: "
            '"explanation" (3-4 sentences: why the score is what it is, and whether to approve) and '
            '"risks" (list of short strings: risks of loading the data as is). Do not change the score.'
        ),
        facts={k: result[k] for k in ("readiness_score", "status", "components", "issues", "recommendations")},
        fallback=fallback,
        name="llm:explain_score",
    )
    result["explanation"] = text["explanation"]
    result["risks"] = text["risks"]
    result["text_source"] = text["_source"]
    return {"readiness": result}
