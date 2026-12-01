# Interview Preparation Guide — DataPilot

## 1. Security & Sandboxing Architecture
- **Read-Only SQLite (`mode=ro`)**: Rejects multi-statement queries and DDL/DML keywords (`DROP`, `DELETE`, `INSERT`, `UPDATE`, `PRAGMA`) via regex + opens SQLite in OS-level read-only URI mode.
- **AST Python Sandbox (`_PythonSafetyVisitor`)**: Parses code into an AST before execution and raises `SandboxSecurityError` on any `Import`, `ImportFrom`, underscore attribute access (`__class__`, `__subclasses__`), or dangerous builtin call (`open`, `eval`, `exec`).

## 2. Two-Minute Explanation & Resume Bullets
- Built **DataPilot** (FastAPI, Pandas, SciPy, PyArrow, React, TypeScript), an autonomous data analysis workspace supporting CSV/Excel/Parquet profiling, statistical testing, and reproducible Markdown reports.
- Engineered read-only SQLite URI NL2SQL and AST-validated sandboxed Python execution with transparent execution traces and IQR anomaly detection.
