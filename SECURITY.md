# Security Policy — DataPilot
1. **Read-Only SQLite Connections**: Connections open in `mode=ro` URI mode and enforce strict single-statement `SELECT` validation.
2. **AST-Sandboxed Python Execution**: All generated or user Python snippets pass an `ast.NodeVisitor` blocking `Import`, `ImportFrom`, `Attribute` starting with `_`, and dangerous builtins (`open`, `eval`, `exec`, `__import__`, `getattr`).
