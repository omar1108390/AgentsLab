"""Data Inspection tools: inspect_file, detect_schema, profile_dataset.

Type detection rule: a column gets type T when at least TYPE_THRESHOLD of its
non-null values parse as T. Values that do not parse are counted as *invalid*
(they are reported by the Quality tools and lower the readiness score).
"""
from __future__ import annotations

import re
import warnings
from typing import Any

import pandas as pd

from .loader import load_dataset

TYPE_THRESHOLD = 0.9
_INT_RE = re.compile(r"^[+-]?\d+$")
_DEC_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_BOOL_VALUES = {"true", "false", "yes", "no", "t", "f", "y", "n"}
_BOOL_TRUE = {"true", "yes", "t", "y", "1"}
_HAS_DIGIT = re.compile(r"\d")
_TIME_PART = re.compile(r"\d{1,2}:\d{2}")
_LEADING_ZERO = re.compile(r"^[+-]?0\d")
# identifiers that look numeric but must stay text (leading zeros, no arithmetic)
_CODE_NAME = re.compile(r"(zip|postal|postcode|phone|tel|iban|siret|siren|isbn|sku)", re.I)


def sql_identifier(name: str) -> str:
    """Turn any column name into a safe snake_case SQL identifier."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name.strip())
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()
    if not s:
        s = "column"
    if s[0].isdigit():
        s = "c_" + s
    return s


# --------------------------------------------------------------------------- parsing helpers

def parse_datetimes(values: pd.Series) -> pd.Series:
    """Parse text to timestamps. Unparseable values become NaT."""
    vals = values.where(values.map(lambda v: isinstance(v, str) and bool(_HAS_DIGIT.search(v)) and len(v) >= 6))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(vals, errors="coerce", format="ISO8601")
        retry = parsed.isna() & vals.notna()
        if retry.any():
            parsed.loc[retry] = pd.to_datetime(vals[retry], errors="coerce", format="mixed")
    return parsed


def parse_value_mask(values: pd.Series, col_type: str) -> pd.Series:
    """Boolean mask: which (non-null) values are valid for `col_type`."""
    s = values.astype(str)
    if col_type == "integer":
        return s.str.match(_INT_RE)
    if col_type == "decimal":
        return s.str.match(_DEC_RE)
    if col_type == "boolean":
        return s.str.lower().isin(_BOOL_VALUES | {"0", "1"})
    if col_type in ("date", "datetime"):
        return parse_datetimes(values).notna()
    return pd.Series(True, index=values.index)


def infer_type(series: pd.Series, name: str = "") -> dict[str, Any]:
    """Infer the dominant type of a column of strings."""
    non_null = series.dropna()
    n = len(non_null)
    if n == 0:
        return {"type": "string", "valid": 0, "invalid": 0, "non_null": 0}

    def result(t: str, valid_mask: pd.Series) -> dict[str, Any]:
        valid = int(valid_mask.sum())
        return {"type": t, "valid": valid, "invalid": n - valid, "non_null": n}

    s = non_null.astype(str)
    lower = s.str.lower()

    bool_mask = lower.isin(_BOOL_VALUES | {"0", "1"})
    if bool_mask.mean() >= TYPE_THRESHOLD and lower.isin(_BOOL_VALUES).any():
        return result("boolean", bool_mask)

    if _CODE_NAME.search(name) or s.str.match(_LEADING_ZERO).any():
        return result("string", pd.Series(True, index=s.index))

    int_mask = s.str.match(_INT_RE)
    dec_mask = s.str.match(_DEC_RE)
    if int_mask.mean() >= TYPE_THRESHOLD:
        # integers with a few decimals are decimals, not "invalid integers"
        if dec_mask.mean() > int_mask.mean():
            return result("decimal", dec_mask)
        return result("integer", int_mask)
    if dec_mask.mean() >= TYPE_THRESHOLD:
        return result("decimal", dec_mask)

    parsed = parse_datetimes(non_null)
    dt_mask = parsed.notna()
    if dt_mask.mean() >= TYPE_THRESHOLD:
        has_time = s[dt_mask].str.contains(_TIME_PART).any()
        return result("datetime" if has_time else "date", dt_mask)

    return result("string", pd.Series(True, index=s.index))


# --------------------------------------------------------------------------- tools

def inspect_file(file_path: str) -> dict[str, Any]:
    """Basic facts about the file: format, size, shape, column names and a preview."""
    ds = load_dataset(file_path)
    preview = ds.df.head(5).astype(object).where(ds.df.head(5).notna(), None).to_dict(orient="records")
    return {
        "file_path": file_path,
        "file_name": file_path.replace("\\", "/").rsplit("/", 1)[-1],
        "format": ds.format,
        "delimiter": ds.delimiter,
        "size_bytes": ds.size_bytes,
        "row_count": int(len(ds.df)),
        "column_count": int(ds.df.shape[1]),
        "columns": list(ds.df.columns),
        "preview": preview,
    }


def detect_schema(file_path: str) -> dict[str, Any]:
    """Detect column types, nullability, consistency and candidate keys."""
    ds = load_dataset(file_path)
    df = ds.df
    dedup = df.drop_duplicates()
    columns = []
    for name in df.columns:
        col = df[name]
        info = infer_type(col, name)
        nulls = int(col.isna().sum())
        d = dedup[name]
        unique_ratio = float(d.nunique(dropna=True) / len(d)) if len(d) else 0.0
        candidate_key = (
            nulls == 0
            and info["invalid"] == 0
            and len(d) > 0
            and d.is_unique
            and info["type"] in ("integer", "string")
        )
        max_len = int(col.dropna().astype(str).str.len().max()) if info["non_null"] else 0
        columns.append(
            {
                "name": name,
                "sql_name": sql_identifier(name),
                "type": info["type"],
                "nullable": nulls > 0 or info["invalid"] > 0,
                "null_count": nulls,
                "invalid_count": info["invalid"],
                "consistent": info["invalid"] == 0,
                "parse_ratio": round(info["valid"] / info["non_null"], 4) if info["non_null"] else 1.0,
                "unique_ratio": round(unique_ratio, 4),
                "max_length": max_len,
                "candidate_key": bool(candidate_key),
            }
        )
    keys = [c for c in columns if c["candidate_key"]]
    # prefer *_id / id columns, then integers, then the first one
    keys.sort(key=lambda c: (not (c["sql_name"] == "id" or c["sql_name"].endswith("_id")), c["type"] != "integer"))
    seen = set()
    for c in columns:  # make sql names unique
        base, i = c["sql_name"], 2
        while c["sql_name"] in seen:
            c["sql_name"] = f"{base}_{i}"
            i += 1
        seen.add(c["sql_name"])
    return {
        "file_name": file_path.replace("\\", "/").rsplit("/", 1)[-1],
        "format": ds.format,
        "row_count": int(len(df)),
        "column_count": int(df.shape[1]),
        "columns": columns,
        "primary_key": keys[0]["name"] if keys else None,
    }


def _num(v: float) -> float | None:
    return None if pd.isna(v) else round(float(v), 4)


def profile_dataset(file_path: str) -> dict[str, Any]:
    """Per-column statistics: counts, distinct values, min/max/mean, top values."""
    ds = load_dataset(file_path)
    df = ds.df
    profile = []
    for name in df.columns:
        col = df[name]
        info = infer_type(col, name)
        non_null = col.dropna()
        entry: dict[str, Any] = {
            "name": name,
            "type": info["type"],
            "non_null": int(len(non_null)),
            "nulls": int(col.isna().sum()),
            "distinct": int(non_null.nunique()),
            "sample_values": non_null.drop_duplicates().head(5).tolist(),
        }
        if info["type"] in ("integer", "decimal"):
            nums = pd.to_numeric(non_null, errors="coerce").dropna()
            if len(nums):
                lo, hi = _num(nums.min()), _num(nums.max())
                if info["type"] == "integer":  # 100000, not 100000.0
                    lo, hi = int(lo), int(hi)
                entry.update(min=lo, max=hi, mean=_num(nums.mean()),
                             median=_num(nums.median()), std=_num(nums.std()))
        elif info["type"] in ("date", "datetime"):
            dts = parse_datetimes(non_null).dropna()
            if len(dts):
                entry.update(min=str(dts.min()), max=str(dts.max()))
        elif info["type"] in ("string", "boolean"):
            top = non_null.value_counts().head(5)
            entry["top_values"] = [{"value": str(k), "count": int(v)} for k, v in top.items()]
            if len(non_null):
                lens = non_null.astype(str).str.len()
                entry.update(min_length=int(lens.min()), max_length=int(lens.max()))
        profile.append(entry)
    return {"row_count": int(len(df)), "column_count": int(df.shape[1]), "columns": profile}
