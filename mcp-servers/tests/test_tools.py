"""Tests of the data tools on small inline datasets and on the demo datasets."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataonboard_tools import inspection, preparation, quality  # noqa: E402
from dataonboard_tools.loader import DatasetError, load_dataset  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "sample-data"


@pytest.fixture
def csv_file(tmp_path):
    def make(text: str, name: str = "data.csv") -> str:
        p = tmp_path / name
        p.write_text(text, encoding="utf-8")
        return str(p)
    return make


def col(schema, name):
    return next(c for c in schema["columns"] if c["name"] == name)


def test_type_detection(csv_file):
    path = csv_file(
        "id,price,qty,active,day,ts,label,zip\n"
        "1,1.5,3,true,2025-01-02,2025-01-02 10:00:00,a,01234\n"
        "2,2,4,false,2025-02-03,2025-02-03 11:30:00,b,75001\n"
        "3,3.25,5,yes,2025-03-04,2025-03-04 12:45:00,c,13008\n"
    )
    s = inspection.detect_schema(path)
    types = {c["name"]: c["type"] for c in s["columns"]}
    assert types == {"id": "integer", "price": "decimal", "qty": "integer", "active": "boolean",
                     "day": "date", "ts": "datetime", "label": "string", "zip": "string"}
    assert s["primary_key"] == "id"


def test_null_tokens_and_whitespace(csv_file):
    path = csv_file("a,b\n1, x \nN/A,null\n3,\n")
    df = load_dataset(path).df
    assert df["a"].isna().sum() == 1
    assert df["b"].tolist()[0] == "x"
    assert quality.check_null_values(path)["missing_cells"] == 3


def test_invalid_values_counted_not_type_changed(csv_file):
    rows = "\n".join(f"{i},2025-01-{(i % 28) + 1:02d}" for i in range(1, 20))
    path = csv_file("n,d\n" + rows + "\nabc,not a date\n")
    s = inspection.detect_schema(path)
    assert col(s, "n")["type"] == "integer" and col(s, "n")["invalid_count"] == 1
    assert col(s, "d")["type"] == "date" and col(s, "d")["invalid_count"] == 1
    inv = quality.detect_invalid_values(path, s)
    assert inv["invalid_values"] == 2 and inv["invalid_dates"] == 1


def test_duplicates_and_key_detection_ignore_exact_copies(csv_file):
    path = csv_file("id,v\n1,a\n2,b\n2,b\n3,c\n")
    assert quality.detect_duplicates(path, ["id"])["duplicate_rows"] == 1
    assert quality.detect_duplicates(path, ["id"])["duplicate_keys"]["id"] == 0
    assert inspection.detect_schema(path)["primary_key"] == "id"


def test_inconsistent_categories(csv_file):
    path = csv_file("c\n" + "USD\n" * 10 + "usd\n" * 2 + "EUR\n" * 5)
    res = quality.detect_inconsistent_categories(path)
    assert res["affected_values"] == 2


def test_bad_files(csv_file, tmp_path):
    with pytest.raises(DatasetError):
        load_dataset(str(tmp_path / "missing.csv"))
    with pytest.raises(DatasetError):
        load_dataset(csv_file("", "empty.csv"))
    with pytest.raises(DatasetError):
        load_dataset(csv_file("[1, 2, 3]", "nums.json"))


def test_json_nested_and_envelope(csv_file):
    path = csv_file(json.dumps({"data": [{"id": 1, "geo": {"lat": "1.5"}}, {"id": 2, "geo": {"lat": "2.5"}}]}),
                    "api.json")
    s = inspection.detect_schema(path)
    assert [c["name"] for c in s["columns"]] == ["id", "geo_lat"]
    assert col(s, "geo_lat")["type"] == "decimal"


def test_sql_identifiers():
    assert inspection.sql_identifier("Customer ID") == "customer_id"
    assert inspection.sql_identifier("createdAt") == "created_at"
    assert inspection.sql_identifier("2nd value") == "c_2nd_value"


# --------------------------------------------------------------------------- demo datasets

@pytest.mark.skipif(not (SAMPLES / "transactions_dirty.csv").exists(), reason="run sample-data/generate.py")
def test_demo_dirty_dataset_findings():
    path = str(SAMPLES / "transactions_dirty.csv")
    s = inspection.detect_schema(path)
    assert s["primary_key"] == "transaction_id"
    assert col(s, "transaction_date")["type"] == "datetime"
    assert quality.detect_duplicates(path)["duplicate_rows"] > 0
    assert quality.detect_invalid_values(path, s)["invalid_dates"] > 0
    assert quality.detect_outliers(path, s)["columns"]["amount"]["count"] == 7
    assert "currency" in quality.detect_inconsistent_categories(path, s)["columns"]


@pytest.mark.skipif(not (SAMPLES / "transactions_clean.csv").exists(), reason="run sample-data/generate.py")
def test_demo_clean_dataset_has_no_issues():
    path = str(SAMPLES / "transactions_clean.csv")
    s = inspection.detect_schema(path)
    assert all(c["consistent"] for c in s["columns"])
    assert quality.check_null_values(path)["missing_cells"] == 0
    assert quality.detect_outliers(path, s)["total_outliers"] == 0


def test_generators(csv_file):
    path = csv_file("id,amount,when\n1,1.5,2025-01-01\n2,x,2025-01-02\n3,2.5,bad\n", "My Sales.csv")
    s = inspection.detect_schema(path)
    q = {"nulls": quality.check_null_values(path), "duplicates": quality.detect_duplicates(path),
         "invalid": quality.detect_invalid_values(path, s), "outliers": quality.detect_outliers(path, s),
         "categories": quality.detect_inconsistent_categories(path, s)}
    sql = preparation.generate_sql(s, q)
    assert sql["table_name"] == "my_sales"
    assert 'PRIMARY KEY ("id")' in sql["sql"] and "staging.try_numeric" in sql["sql"]
    cfg = preparation.generate_ingestion_config(s, q)
    assert cfg["target"]["primary_key"] == ["id"]
    assert any(r["rule"] == "valid_type" for r in cfg["quality_rules"])
    docs = preparation.generate_documentation(s, q, {"readiness_score": 80, "status": "conditionally_ready"})
    assert "# Data Dictionary" in docs["data_dictionary"] and "80/100" in docs["quality_report"]
