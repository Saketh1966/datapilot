"""Tests for DataPilot profiling, CSV/Parquet ingestion, read-only SQL, AST Python sandbox, and statistical tests."""

import io
from fastapi.testclient import TestClient

from datapilot.main import create_app


def test_profiling_validation_and_stat_tests() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/health").status_code == 200
        prof = client.get("/api/v1/datasets/demo-saas/profile").json()["profile"]
        assert prof["row_count"] == 300
        mrr_col = next(c for c in prof["columns"] if c["name"] == "mrr_usd")
        assert mrr_col["missing_count"] == 2

        val = client.post(
            "/api/v1/validate",
            json={"dataset_id": "demo-saas", "rules": [{"column": "mrr_usd", "rule": "not_null"}, {"column": "account_id", "rule": "unique"}]},
        ).json()
        assert val["all_passed"] is False
        assert val["checks"][0]["violations"] == 2
        assert val["checks"][1]["passed"] is True

        st = client.post(
            "/api/v1/stat-test",
            json={"dataset_id": "demo-saas", "test_type": "pearson", "col_a": "active_users", "col_b": "mrr_usd"},
        )
        assert st.status_code == 200
        assert st.json()["statistic"] > 0.5


def test_readonly_sql_and_python_sandbox_security() -> None:
    with TestClient(create_app()) as client:
        ok_sql = client.post("/api/v1/nl2sql", json={"dataset_id": "demo-saas", "question": "average mrr by plan"})
        assert ok_sql.status_code == 200
        assert ok_sql.json()["read_only_enforced"] is True
        assert ok_sql.json()["row_count"] == 3

        # Blocked write SQL
        bad_sql = client.post("/api/v1/nl2sql", json={"dataset_id": "demo-saas", "question": "drop", "override_code": "DROP TABLE dataset"})
        assert bad_sql.status_code == 400

        ok_py = client.post("/api/v1/nl2python", json={"dataset_id": "demo-saas", "question": "find latency anomalies"})
        assert ok_py.status_code == 200
        assert ok_py.json()["sandbox_ast_verified"] is True

        # Blocked unsafe import / dunder escape
        bad_py = client.post("/api/v1/nl2python", json={"dataset_id": "demo-saas", "question": "hack", "override_code": "import os\nresult = os.listdir('.')"})
        assert bad_py.status_code == 400

        # Upload CSV
        csv_bytes = b"id,score\n1,10\n2,20\n"
        up = client.post("/api/v1/datasets/upload", files={"file": ("scores.csv", io.BytesIO(csv_bytes), "text/csv")})
        assert up.status_code == 200
        assert up.json()["profile"]["row_count"] == 2
