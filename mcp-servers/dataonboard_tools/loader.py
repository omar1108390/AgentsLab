"""Load a dataset (CSV or JSON) from local disk or MinIO into a DataFrame of strings.

Every cell is loaded as text (or NaN) on purpose: type detection is done by our own
code in `inspection.py`, so that a column like "amount" with a few bad values is
reported as `decimal` with N invalid values, instead of silently becoming `object`.

Paths:
  /local/path/file.csv          read from disk
  s3://bucket/key/file.csv      read from MinIO (MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY)
"""
from __future__ import annotations

import csv
import io
import json
import os
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

MAX_BYTES = int(os.getenv("MAX_FILE_BYTES", str(50 * 1024 * 1024)))
NULL_TOKENS = {"", "na", "n/a", "null", "none", "nan", "nil"}


class DatasetError(ValueError):
    """The file is missing, too large or cannot be parsed."""


@dataclass
class Dataset:
    path: str
    format: str  # "csv" or "json"
    size_bytes: int
    df: pd.DataFrame  # all values are str or NaN
    delimiter: str | None = None


# --------------------------------------------------------------------------- reading bytes

def _read_s3(path: str) -> bytes:
    from minio import Minio  # imported lazily: not needed for local files

    bucket, _, key = path[len("s3://"):].partition("/")
    endpoint = os.getenv("MINIO_ENDPOINT", "localhost:9000")
    client = Minio(
        endpoint.replace("http://", "").replace("https://", ""),
        access_key=os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("MINIO_SECRET_KEY", "minioadmin"),
        secure=endpoint.startswith("https://"),
    )
    try:
        stat = client.stat_object(bucket, key)
        if stat.size and stat.size > MAX_BYTES:
            raise DatasetError(f"File is too large ({stat.size} bytes, limit {MAX_BYTES})")
        resp = client.get_object(bucket, key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()
    except DatasetError:
        raise
    except Exception as exc:  # minio raises several error types
        reason = getattr(exc, "message", None) or getattr(exc, "code", None) or str(exc)
        raise DatasetError(f"Cannot read {path} from object storage: {reason}") from exc


def read_bytes(path: str) -> bytes:
    if path.startswith("s3://"):
        return _read_s3(path)
    p = Path(path)
    if not p.is_file():
        raise DatasetError(f"File not found: {path}")
    if p.stat().st_size > MAX_BYTES:
        raise DatasetError(f"File is too large ({p.stat().st_size} bytes, limit {MAX_BYTES})")
    return p.read_bytes()


# --------------------------------------------------------------------------- parsing

def _detect_format(path: str, raw: bytes) -> str:
    lower = path.lower()
    if lower.endswith((".json", ".jsonl", ".ndjson")):
        return "json"
    if lower.endswith((".csv", ".tsv", ".txt")):
        return "csv"
    head = raw.lstrip()[:1]
    return "json" if head in (b"[", b"{") else "csv"


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise DatasetError("Cannot decode file (not UTF-8 or Latin-1)")


def _normalize_cells(df: pd.DataFrame) -> pd.DataFrame:
    """Strip text and turn the usual null spellings into real NaN."""

    def clean(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        if isinstance(v, (list, dict)):
            return json.dumps(v, ensure_ascii=False)
        s = str(v).strip()
        return None if s.lower() in NULL_TOKENS else s

    out = pd.DataFrame({c: [clean(v) for v in df[c].tolist()] for c in df.columns}, dtype=object)
    return out


def _parse_csv(text: str) -> tuple[pd.DataFrame, str]:
    sample = text[:65536]
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","
    try:
        df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=False)
    except Exception as exc:
        raise DatasetError(f"Cannot parse CSV: {exc}") from exc
    return df, delimiter


def _parse_json(text: str) -> pd.DataFrame:
    text = text.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # JSON Lines
        try:
            data = [json.loads(line) for line in text.splitlines() if line.strip()]
        except json.JSONDecodeError as exc:
            raise DatasetError(f"Cannot parse JSON: {exc}") from exc
    if isinstance(data, dict):
        # common API envelope: {"data": [...]} / {"results": [...]} / {"items": [...]}
        lists = [v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        data = lists[0] if lists else [data]
    if not isinstance(data, list) or not data:
        raise DatasetError("JSON must be a non-empty list of records")
    if not all(isinstance(r, dict) for r in data):
        raise DatasetError("JSON list must contain objects (records)")
    return pd.json_normalize(data, sep="_")


_CACHE: "OrderedDict[tuple, Dataset]" = OrderedDict()
_CACHE_SIZE = 8


def load_dataset(path: str) -> Dataset:
    """Load and cache a dataset. Local files are cached by (path, mtime)."""
    key: tuple
    if path.startswith("s3://"):
        key = (path,)
    else:
        p = Path(path)
        key = (str(p.resolve()), p.stat().st_mtime if p.exists() else 0)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]

    raw = read_bytes(path)
    if not raw.strip():
        raise DatasetError("File is empty")
    fmt = _detect_format(path, raw)
    text = _decode(raw)
    delimiter = None
    if fmt == "csv":
        df, delimiter = _parse_csv(text)
    else:
        df = _parse_json(text)
    if df.shape[1] == 0:
        raise DatasetError("No columns found")
    df.columns = [str(c).strip() for c in df.columns]
    ds = Dataset(path=path, format=fmt, size_bytes=len(raw), df=_normalize_cells(df), delimiter=delimiter)

    _CACHE[key] = ds
    while len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return ds
