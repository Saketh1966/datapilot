"""FastAPI application for DataPilot autonomous AI data analysis workspace."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from datapilot import __version__
from datapilot.profiler import (
    generate_demo_dataframe,
    load_dataframe_bytes,
    profile_dataframe,
    run_statistical_test,
    validate_dataframe,
)
from datapilot.sandbox import (
    SandboxSecurityError,
    execute_readonly_sql,
    execute_sandboxed_python,
    nl_to_python,
    nl_to_sql,
)


class QueryRequest(BaseModel):
    dataset_id: str = "demo-saas"
    question: str = Field(..., min_length=2)
    override_code: str | None = None


class ValidateRequest(BaseModel):
    dataset_id: str = "demo-saas"
    rules: list[dict[str, Any]]


class StatTestRequest(BaseModel):
    dataset_id: str = "demo-saas"
    test_type: str
    col_a: str
    col_b: str
    group_col: str | None = None


def create_app() -> FastAPI:
    datasets: dict[str, dict[str, Any]] = {
        "demo-saas": {
            "name": "Synthetic SaaS Account Telemetry (Demo)",
            "is_synthetic": True,
            "df": generate_demo_dataframe(),
        }
    }
    traces: list[dict[str, Any]] = []

    app = FastAPI(title="DataPilot", version=__version__)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

    def _get_df(ds_id: str) -> pd.DataFrame:
        if ds_id not in datasets:
            raise HTTPException(status_code=404, detail=f"Dataset '{ds_id}' not found")
        return datasets[ds_id]["df"]

    @app.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__, "datasets": len(datasets)}

    @app.get("/api/v1/datasets")
    async def list_datasets() -> dict[str, Any]:
        return {
            "datasets": [
                {"id": k, "name": v["name"], "is_synthetic": v["is_synthetic"], "rows": len(v["df"]), "cols": len(v["df"].columns)}
                for k, v in datasets.items()
            ]
        }

    @app.post("/api/v1/datasets/upload")
    async def upload_dataset(file: UploadFile = File(...)) -> dict[str, Any]:
        raw = await file.read()
        try:
            df = load_dataframe_bytes(file.filename or "data.csv", raw)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        ds_id = (file.filename or "upload").rsplit(".", 1)[0].lower()
        datasets[ds_id] = {"name": file.filename or ds_id, "is_synthetic": False, "df": df}
        return {"dataset_id": ds_id, "profile": profile_dataframe(df)}

    @app.get("/api/v1/datasets/{ds_id}/profile")
    async def get_profile(ds_id: str) -> dict[str, Any]:
        df = _get_df(ds_id)
        return {"dataset_id": ds_id, "is_synthetic": datasets[ds_id]["is_synthetic"], "profile": profile_dataframe(df)}

    @app.post("/api/v1/nl2sql")
    async def run_nl2sql(body: QueryRequest) -> dict[str, Any]:
        df = _get_df(body.dataset_id)
        sql = body.override_code or nl_to_sql(body.question, df)
        try:
            res = execute_readonly_sql(df, sql)
            traces.insert(0, {"kind": "nl2sql", "question": body.question, "sql": res["sql"], "duration_ms": res["duration_ms"]})
            return res
        except SandboxSecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/nl2python")
    async def run_nl2python(body: QueryRequest) -> dict[str, Any]:
        df = _get_df(body.dataset_id)
        code = body.override_code or nl_to_python(body.question, df)
        try:
            res = execute_sandboxed_python(df, code)
            traces.insert(0, {"kind": "nl2python", "question": body.question, "code": code, "duration_ms": res["duration_ms"]})
            return res
        except SandboxSecurityError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/validate")
    async def validate(body: ValidateRequest) -> dict[str, Any]:
        df = _get_df(body.dataset_id)
        return validate_dataframe(df, body.rules)

    @app.post("/api/v1/stat-test")
    async def stat_test(body: StatTestRequest) -> dict[str, Any]:
        df = _get_df(body.dataset_id)
        try:
            return run_statistical_test(df, body.test_type, body.col_a, body.col_b, body.group_col)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/datasets/{ds_id}/report")
    async def export_report(ds_id: str) -> dict[str, Any]:
        df = _get_df(ds_id)
        prof = profile_dataframe(df)
        lines = [
            f"# DataPilot Analytical Report — {datasets[ds_id]['name']}",
            f"- Rows: {prof['row_count']} | Columns: {prof['column_count']} | Duplicates: {prof['duplicate_rows']}",
            "",
            "## Column Summary",
            *[f"- `{c['name']}` ({c['dtype']}): {c['missing_count']} missing ({c['missing_pct']}%)" for c in prof["columns"]],
            "",
            "## Top Correlations",
            *[f"- `{x['col_a']}` vs `{x['col_b']}`: Pearson r = `{x['pearson_r']}`" for x in prof["top_correlations"][:5]],
            "",
            f"## Execution Traces ({len(traces)} recorded)",
            *[f"- [{t['kind']}] {t['question']} ({t['duration_ms']} ms)" for t in traces[:10]],
        ]
        return {"markdown": "\n".join(lines), "traces": traces[:20]}

    dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
