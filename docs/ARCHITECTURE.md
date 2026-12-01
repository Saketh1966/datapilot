# System Architecture — DataPilot
```text
CSV / Excel / Parquet / Demo Dataset
        │
        ▼
Profiler & Validator (profiler.py: stats, missingness, IQR/Z-score anomalies, scipy.stats tests)
        │
        ├──► Read-Only SQLite Engine (sandbox.py: mode=ro + SELECT-only guard)
        ├──► AST-Sandboxed Python Runner (sandbox.py: blocks imports, dunders, I/O)
        └──► Report Generator (reproducible Markdown + execution traces)
        │
        ▼
FastAPI Server (main.py) + React/TypeScript Analytics Workspace
```
