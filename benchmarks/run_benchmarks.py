"""Benchmark for DataPilot profiling, read-only SQLite, and AST-sandboxed Python execution."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datapilot.profiler import generate_demo_dataframe, profile_dataframe
from datapilot.sandbox import execute_readonly_sql, execute_sandboxed_python, nl_to_python, nl_to_sql


def main() -> None:
    df = generate_demo_dataframe(n_rows=1000)
    t0 = time.perf_counter()
    profile_dataframe(df)
    prof_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    t1 = time.perf_counter()
    sql_res = execute_readonly_sql(df, nl_to_sql("average mrr by plan", df))
    sql_ms = round((time.perf_counter() - t1) * 1000.0, 2)

    t2 = time.perf_counter()
    py_res = execute_sandboxed_python(df, nl_to_python("find latency anomalies", df))
    py_ms = round((time.perf_counter() - t2) * 1000.0, 2)

    print(json.dumps({"rows": len(df), "profile_ms": prof_ms, "readonly_sql_ms": sql_ms, "sandbox_py_ms": py_ms, "sql_rows": sql_res["row_count"], "py_rows": len(py_res["rows"])}, indent=2))


if __name__ == "__main__":
    main()
