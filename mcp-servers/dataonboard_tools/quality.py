"""Data Quality tools: check_null_values, detect_duplicates, detect_invalid_values, detect_outliers.

All numbers here are computed by code. The LLM only explains them afterwards.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from .inspection import detect_schema, parse_value_mask
from .loader import load_dataset

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
OUTLIER_IQR_K = 3.0  # Tukey "far out" fence: only flags extreme values


def _schema_columns(file_path: str, schema: dict | None) -> list[dict]:
    if schema and schema.get("columns"):
        return schema["columns"]
    return detect_schema(file_path)["columns"]


def check_null_values(file_path: str) -> dict[str, Any]:
    """Count missing cells overall and per column."""
    df = load_dataset(file_path).df
    rows = len(df)
    total_cells = int(df.size)
    per_col = {}
    for name in df.columns:
        missing = int(df[name].isna().sum())
        if missing:
            per_col[name] = {"missing": missing, "pct": round(100 * missing / rows, 2) if rows else 0.0}
    missing_cells = sum(v["missing"] for v in per_col.values())
    return {
        "total_cells": total_cells,
        "missing_cells": int(missing_cells),
        "missing_pct": round(100 * missing_cells / total_cells, 2) if total_cells else 0.0,
        "columns": per_col,
        "empty_columns": [c for c, v in per_col.items() if v["missing"] == rows],
    }


def detect_duplicates(file_path: str, key_columns: list[str] | None = None) -> dict[str, Any]:
    """Count fully duplicated rows and, optionally, duplicated key values."""
    df = load_dataset(file_path).df
    dup_mask = df.duplicated(keep="first")
    result: dict[str, Any] = {
        "total_rows": int(len(df)),
        "duplicate_rows": int(dup_mask.sum()),
        "duplicate_pct": round(100 * dup_mask.mean(), 2) if len(df) else 0.0,
        "example_row_indexes": [int(i) for i in df.index[dup_mask][:5]],
        "duplicate_keys": {},
    }
    for key in key_columns or []:
        if key in df.columns:
            # key values repeated across rows that are NOT exact duplicates (real conflicts)
            distinct_rows = df.drop_duplicates()
            conflicts = distinct_rows[key].dropna().duplicated(keep="first").sum()
            result["duplicate_keys"][key] = int(conflicts)
    return result


def detect_invalid_values(file_path: str, schema: dict | None = None) -> dict[str, Any]:
    """Find values that do not match their column's type (bad dates, non-numbers, bad emails)."""
    df = load_dataset(file_path).df
    columns = _schema_columns(file_path, schema)
    per_col = {}
    total_checked = 0
    invalid_total = 0
    invalid_dates = 0
    for col in columns:
        name, ctype = col["name"], col["type"]
        if name not in df.columns:
            continue
        values = df[name].dropna()
        total_checked += len(values)
        if ctype == "string" and "email" in name.lower():
            mask = values.astype(str).str.match(_EMAIL_RE)
            rule = "email_format"
        elif ctype == "string":
            continue
        else:
            mask = parse_value_mask(values, ctype)
            rule = f"{ctype}_format"
        bad = values[~mask]
        if len(bad):
            per_col[name] = {
                "type": ctype,
                "rule": rule,
                "invalid": int(len(bad)),
                "pct": round(100 * len(bad) / len(values), 2),
                "examples": bad.drop_duplicates().head(5).astype(str).tolist(),
            }
            invalid_total += len(bad)
            if ctype in ("date", "datetime"):
                invalid_dates += len(bad)
    return {
        "total_values_checked": int(total_checked),
        "invalid_values": int(invalid_total),
        "invalid_dates": int(invalid_dates),
        "columns": per_col,
    }


def detect_outliers(file_path: str, schema: dict | None = None) -> dict[str, Any]:
    """Flag extreme numeric values with the IQR rule (k = 3). Key-like columns are skipped."""
    df = load_dataset(file_path).df
    columns = _schema_columns(file_path, schema)
    per_col = {}
    for col in columns:
        name = col["name"]
        sql = col.get("sql_name", name.lower())
        if col["type"] not in ("integer", "decimal") or name not in df.columns:
            continue
        if col.get("candidate_key") or sql == "id" or sql.endswith("_id"):
            continue
        nums = pd.to_numeric(df[name], errors="coerce").dropna()
        if len(nums) < 10:
            continue
        # amounts, prices, counts... are usually right-skewed: apply the rule on a log scale
        log_scale = bool((nums > 0).all() and nums.skew() > 1)
        values = np.log(nums) if log_scale else nums
        q1, q3 = values.quantile(0.25), values.quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            continue
        low, high = q1 - OUTLIER_IQR_K * iqr, q3 + OUTLIER_IQR_K * iqr
        out = nums[(values < low) | (values > high)]
        if log_scale:
            low, high = float(np.exp(low)), float(np.exp(high))
        if len(out):
            per_col[name] = {
                "count": int(len(out)),
                "lower_bound": round(float(low), 4),
                "upper_bound": round(float(high), 4),
                "scale": "log" if log_scale else "linear",
                "examples": [round(float(v), 4) for v in out.sort_values(ascending=False).head(5)],
            }
    return {
        "method": f"IQR (k={OUTLIER_IQR_K}, log scale for skewed positive columns)",
        "total_outliers": int(sum(v["count"] for v in per_col.values())),
        "columns": per_col,
    }


def detect_inconsistent_categories(file_path: str, schema: dict | None = None) -> dict[str, Any]:
    """Low-cardinality text columns where the same value is spelled differently ("USD" vs "usd")."""
    df = load_dataset(file_path).df
    columns = _schema_columns(file_path, schema)
    per_col = {}
    for col in columns:
        name = col["name"]
        if col["type"] != "string" or name not in df.columns:
            continue
        values = df[name].dropna().astype(str)
        if values.nunique() > 50 or values.nunique() < 2:
            continue
        groups: dict[str, set[str]] = {}
        for v in values.unique():
            groups.setdefault(v.strip().lower(), set()).add(v)
        variants = {k: sorted(v) for k, v in groups.items() if len(v) > 1}
        if variants:
            canonical = values.value_counts()
            affected = 0
            for spellings in variants.values():
                main = max(spellings, key=lambda s: canonical.get(s, 0))
                affected += int(sum(canonical.get(s, 0) for s in spellings if s != main))
            per_col[name] = {"variants": variants, "affected_rows": affected}
    return {"columns": per_col, "affected_values": int(sum(v["affected_rows"] for v in per_col.values()))}
