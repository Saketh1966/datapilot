<p align="center"><img src="assets/banner.svg" alt="DataPilot Banner" width="100%" /></p>
<h1 align="center">DataPilot</h1>
<p align="center"><strong>Autonomous AI Data Analysis Workspace with CSV/Excel/Parquet Profiling, Read-Only NL2SQL, AST-Sandboxed Python Execution, Statistical Testing, and Reproducible Analytical Reports.</strong></p>

## Preview
<p align="center"><img src="assets/datapilot_overview.png" alt="DataPilot Profiling Dashboard" width="100%" /></p>

## Key Features
- **Multi-Format Ingestion**: CSV, Excel (`.xlsx`), and Parquet (`pyarrow`) plus synthetic SaaS demo dataset.
- **Automated Profiling & Validation**: Missingness, unique counts, quartiles, IQR outlier counts, Pearson correlations, and declarative rule checks (`not_null`, `positive`, `unique`, `range`).
- **Read-Only NL-to-SQL**: Executes `SELECT`-only queries inside `file:...?mode=ro` SQLite URI connections.
- **AST-Sandboxed NL-to-Python**: Validates snippets via `ast.NodeVisitor` blocking `import`, dunders, and I/O before execution on an isolated DataFrame copy.
- **Statistical Testing & Reproducible Reports**: `scipy.stats` Welch t-test, Pearson r, and Chi-square contingency tests plus exportable Markdown reports with full execution traces.

## Quick Start & Tests
```bash
pip install -e ".[dev]"
cd frontend && npm install && npm run build && cd ..
uvicorn datapilot.main:app --host 127.0.0.1 --port 8006
pytest -v && python benchmarks/run_benchmarks.py
```

## Documentation
- [PRD](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [Interview Guide](docs/INTERVIEW_GUIDE.md)
