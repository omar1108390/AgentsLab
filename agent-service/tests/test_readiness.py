from app.agents.readiness_agent import compute_readiness, issues_and_fixes, status_for


def _quality(missing=0, cells=600, dups=0, rows=100, invalid=0, checked=600, categories=0,
             invalid_cols=None, category_cols=None):
    return {
        "nulls": {"total_cells": cells, "missing_cells": missing, "columns": {}},
        "duplicates": {"total_rows": rows, "duplicate_rows": dups},
        "invalid": {"total_values_checked": checked, "invalid_values": invalid, "columns": invalid_cols or {}},
        "outliers": {"columns": {}},
        "categories": {"affected_values": categories, "columns": category_cols or {}},
    }


SCHEMA = {"primary_key": "id", "columns": [{"name": f"c{i}", "sql_name": f"c{i}"} for i in range(6)]}


def test_perfect_dataset_scores_100():
    r = compute_readiness(SCHEMA, _quality())
    assert r["readiness_score"] == 100 and r["status"] == "ready"


def test_formula_weights():
    # completeness 0.9, uniqueness 0.5, validity 0.8, consistency 4/6
    q = _quality(missing=60, dups=50, invalid=120,
                 invalid_cols={"c0": {}, "c1": {}})
    r = compute_readiness(SCHEMA, q)
    expected = round(100 * (0.35 * 0.9 + 0.20 * 0.5 + 0.30 * 0.8 + 0.15 * 4 / 6))
    assert r["readiness_score"] == expected


def test_status_thresholds():
    assert status_for(90) == "ready"
    assert status_for(89) == "conditionally_ready"
    assert status_for(70) == "conditionally_ready"
    assert status_for(69) == "not_ready"


def test_empty_dataset_does_not_divide_by_zero():
    r = compute_readiness({"columns": []}, _quality(cells=0, rows=0, checked=0))
    assert r["readiness_score"] == 100


def test_missing_key_is_an_issue():
    issues, fixes = issues_and_fixes({"primary_key": None, "columns": []}, _quality())
    assert any("key" in i for i in issues) and fixes
