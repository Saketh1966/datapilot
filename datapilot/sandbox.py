"""Read-only SQLite NL2SQL & AST-sandboxed NL2Python execution with transparent traces."""

from __future__ import annotations

import ast
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|REPLACE|PRAGMA|VACUUM)\b",
    re.IGNORECASE,
)


class SandboxSecurityError(ValueError):
    """Raised when generated or user SQL/Python violates read-only or AST sandbox rules."""


class _PythonSafetyVisitor(ast.NodeVisitor):
    """Block imports, dunder attributes, file/system calls, and exec/eval."""

    BANNED_CALLS = {"open", "eval", "exec", "compile", "__import__", "getattr", "setattr", "delattr", "globals", "locals", "vars", "input"}

    def visit_Import(self, node: ast.Import) -> None:
        raise SandboxSecurityError("Imports are forbidden inside the DataPilot Python sandbox.")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        raise SandboxSecurityError("Imports are forbidden inside the DataPilot Python sandbox.")

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr.startswith("_"):
            raise SandboxSecurityError(f"Access to private/dunder attribute '{node.attr}' is forbidden.")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in self.BANNED_CALLS:
            raise SandboxSecurityError(f"Builtin call '{node.func.id}' is forbidden in sandbox.")
        self.generic_visit(node)


def nl_to_sql(question: str, df: pd.DataFrame, table_name: str = "dataset") -> str:
    """Deterministic NL-to-SQL translator over schema columns."""
    q = question.lower()
    cols = list(df.columns)
    num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in cols if c not in num_cols]

    target_num = next((c for c in num_cols if c.lower() in q or c.split("_")[0] in q), num_cols[0] if num_cols else "*")
    target_cat = next((c for c in cat_cols if c.lower() in q), cat_cols[0] if cat_cols else None)

    if any(w in q for w in ("average", "avg", "mean", "by ", "group", "breakdown")) and target_cat and target_num != "*":
        return (
            f"SELECT {target_cat}, COUNT(*) AS count, ROUND(AVG({target_num}), 2) AS avg_{target_num}, "
            f"ROUND(MAX({target_num}), 2) AS max_{target_num} "
            f"FROM {table_name} GROUP BY {target_cat} ORDER BY avg_{target_num} DESC LIMIT 20"
        )
    if "top" in q or "highest" in q or "anomaly" in q or "outlier" in q:
        order_col = target_num if target_num != "*" else cols[0]
        return f"SELECT * FROM {table_name} ORDER BY {order_col} DESC LIMIT 15"
    if "missing" in q or "null" in q:
        null_col = next((c for c in cols if c.lower() in q), num_cols[0] if num_cols else cols[0])
        return f"SELECT * FROM {table_name} WHERE {null_col} IS NULL LIMIT 25"
    return f"SELECT * FROM {table_name} LIMIT 15"


def execute_readonly_sql(df: pd.DataFrame, sql: str, table_name: str = "dataset") -> dict[str, Any]:
    """Load DataFrame into a temporary read-only SQLite URI DB and run verified SELECT query."""
    cleaned = sql.strip().rstrip(";")
    if not cleaned.lower().startswith("select"):
        raise SandboxSecurityError("Only read-only SELECT queries are permitted.")
    if ";" in cleaned or _FORBIDDEN_SQL_RE.search(cleaned):
        raise SandboxSecurityError("Write, DDL, or multi-statement SQL operations are blocked.")

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "readonly.db"
        w_conn = sqlite3.connect(str(db_path))
        df.to_sql(table_name, w_conn, if_exists="replace", index=False)
        w_conn.commit()
        w_conn.close()

        ro_uri = f"file:{db_path.as_posix()}?mode=ro"
        r_conn = sqlite3.connect(ro_uri, uri=True)
        try:
            out_df = pd.read_sql_query(cleaned, r_conn)
        finally:
            r_conn.close()

    return {
        "sql": cleaned,
        "read_only_enforced": True,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "row_count": len(out_df),
        "columns": list(out_df.columns),
        "rows": out_df.head(50).fillna("NULL").to_dict(orient="records"),
    }


def nl_to_python(question: str, df: pd.DataFrame) -> str:
    """Deterministic NL-to-Python pandas expression generator."""
    q = question.lower()
    num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = [c for c in df.columns if c not in num_cols]
    target_num = next((c for c in num_cols if c.lower() in q or c.split("_")[0] in q), num_cols[0] if num_cols else df.columns[0])
    target_cat = next((c for c in cat_cols if c.lower() in q), cat_cols[0] if cat_cols else None)

    if "anomaly" in q or "outlier" in q:
        return (
            f"s = df['{target_num}'].dropna()\n"
            f"z = (df['{target_num}'] - s.mean()) / s.std()\n"
            f"result = df[z.abs() > 2.5].head(15)"
        )
    if target_cat and any(w in q for w in ("group", "mean", "average", "compare", "by ")):
        return f"result = df.groupby('{target_cat}')['{target_num}'].agg(['count', 'mean', 'median', 'max']).round(2).reset_index()"
    return f"result = df.describe(include='all').round(2).reset_index()"


def execute_sandboxed_python(df: pd.DataFrame, code: str) -> dict[str, Any]:
    """Validate Python code AST and execute against an isolated DataFrame copy."""
    tree = ast.parse(code, mode="exec")
    _PythonSafetyVisitor().visit(tree)

    safe_builtins = {
        "len": len, "min": min, "max": max, "sum": sum, "round": round,
        "sorted": sorted, "abs": abs, "list": list, "dict": dict, "str": str, "int": int, "float": float,
    }
    env: dict[str, Any] = {"__builtins__": safe_builtins, "df": df.copy(), "pd": pd, "np": np}
    t0 = time.perf_counter()
    exec(compile(tree, "<datapilot-sandbox>", "exec"), env, env)
    dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    res = env.get("result")
    if isinstance(res, pd.DataFrame):
        preview = res.head(30).fillna("NULL").to_dict(orient="records")
        cols = list(res.columns)
    elif isinstance(res, pd.Series):
        res_df = res.reset_index()
        preview = res_df.head(30).fillna("NULL").to_dict(orient="records")
        cols = list(res_df.columns)
    else:
        preview = [{"value": str(res)}]
        cols = ["value"]

    return {
        "code": code,
        "sandbox_ast_verified": True,
        "duration_ms": dur_ms,
        "columns": cols,
        "rows": preview,
    }
