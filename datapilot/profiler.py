"""Dataset ingestion (CSV/Excel/Parquet), profiling, validation, statistical tests, and anomaly detection."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def generate_demo_dataframe(n_rows: int = 300, seed: int = 42) -> pd.DataFrame:
    """Create a realistic synthetic SaaS account & revenue telemetry dataset (clearly labeled synthetic)."""
    rng = np.random.default_rng(seed)
    plans = rng.choice(["free", "pro", "enterprise"], size=n_rows, p=[0.45, 0.40, 0.15])
    regions = rng.choice(["NA", "EU", "APAC"], size=n_rows, p=[0.5, 0.3, 0.2])
    active_users = np.where(
        plans == "enterprise",
        rng.integers(40, 220, size=n_rows),
        np.where(plans == "pro", rng.integers(8, 55, size=n_rows), rng.integers(1, 12, size=n_rows)),
    ).astype(float)
    base_mrr = np.where(plans == "enterprise", 1200.0, np.where(plans == "pro", 149.0, 0.0))
    mrr_usd = np.round(base_mrr + active_users * rng.uniform(4.5, 9.0, size=n_rows), 2)
    latency_ms = np.round(rng.normal(125.0, 22.0, size=n_rows), 2)
    churn_risk = np.round(np.clip(0.18 + 0.002 * (latency_ms - 120.0) - 0.001 * active_users + rng.normal(0, 0.05, size=n_rows), 0.01, 0.99), 3)

    # Inject deliberate anomalies & missing values for profiling/validation demos
    latency_ms[[12, 85, 214]] = [890.5, 1140.2, 975.0]
    mrr_usd[[45, 190]] = np.nan

    return pd.DataFrame(
        {
            "account_id": [f"ACC-{1000 + i}" for i in range(n_rows)],
            "plan": plans,
            "region": regions,
            "active_users": active_users,
            "mrr_usd": mrr_usd,
            "latency_ms": latency_ms,
            "churn_risk": churn_risk,
        }
    )


def load_dataframe_bytes(filename: str, raw: bytes) -> pd.DataFrame:
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "csv":
        return pd.read_csv(io.BytesIO(raw))
    if ext in {"xlsx", "xls"}:
        return pd.read_excel(io.BytesIO(raw))
    if ext == "parquet":
        return pd.read_parquet(io.BytesIO(raw))
    raise ValueError(f"Unsupported file format '.{ext}'. Use CSV, Excel (.xlsx), or Parquet.")


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Compute column profiles, missingness, correlations, and IQR/Z-score anomaly summary."""
    cols = []
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()

    for col in df.columns:
        s = df[col]
        null_cnt = int(s.isna().sum())
        entry: dict[str, Any] = {
            "name": col,
            "dtype": str(s.dtype),
            "non_null": int(s.notna().sum()),
            "missing_count": null_cnt,
            "missing_pct": round(null_cnt / max(1, len(df)) * 100.0, 2),
            "unique_count": int(s.nunique(dropna=True)),
        }
        if col in numeric_cols and s.notna().sum() > 0:
            clean = s.dropna()
            q1, q3 = float(clean.quantile(0.25)), float(clean.quantile(0.75))
            iqr = q3 - q1
            outliers = int(((clean < q1 - 1.5 * iqr) | (clean > q3 + 1.5 * iqr)).sum())
            entry.update(
                {
                    "mean": round(float(clean.mean()), 3),
                    "std": round(float(clean.std(ddof=1)) if len(clean) > 1 else 0.0, 3),
                    "min": round(float(clean.min()), 3),
                    "median": round(float(clean.median()), 3),
                    "max": round(float(clean.max()), 3),
                    "iqr_outliers": outliers,
                }
            )
        else:
            top = s.mode(dropna=True)
            entry["top_value"] = str(top.iloc[0]) if len(top) > 0 else None
        cols.append(entry)

    corr_pairs: list[dict[str, Any]] = []
    if len(numeric_cols) >= 2:
        corr_df = df[numeric_cols].corr()
        for i in range(len(numeric_cols)):
            for j in range(i + 1, len(numeric_cols)):
                c1, c2 = numeric_cols[i], numeric_cols[j]
                val = corr_df.loc[c1, c2]
                if pd.notna(val):
                    corr_pairs.append({"col_a": c1, "col_b": c2, "pearson_r": round(float(val), 4)})
        corr_pairs.sort(key=lambda x: -abs(x["pearson_r"]))

    return {
        "row_count": len(df),
        "column_count": len(df.columns),
        "duplicate_rows": int(df.duplicated().sum()),
        "columns": cols,
        "top_correlations": corr_pairs[:8],
    }


def validate_dataframe(df: pd.DataFrame, rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Run declarative data quality assertions (`not_null`, `positive`, `unique`, `range`)."""
    results = []
    for r in rules:
        col = r["column"]
        rule = r["rule"]
        if col not in df.columns:
            results.append({"column": col, "rule": rule, "passed": False, "violations": len(df), "detail": "Missing column"})
            continue
        s = df[col]
        if rule == "not_null":
            viol = int(s.isna().sum())
        elif rule == "positive":
            viol = int((pd.to_numeric(s, errors="coerce") <= 0).sum())
        elif rule == "unique":
            viol = int(s.duplicated().sum())
        elif rule == "range":
            lo, hi = float(r.get("min", -1e18)), float(r.get("max", 1e18))
            num = pd.to_numeric(s, errors="coerce")
            viol = int(((num < lo) | (num > hi)).sum())
        else:
            viol = 0
        results.append({"column": col, "rule": rule, "passed": viol == 0, "violations": viol})
    return {"all_passed": all(x["passed"] for x in results), "checks": results}


def run_statistical_test(
    df: pd.DataFrame, test_type: str, col_a: str, col_b: str, group_col: str | None = None
) -> dict[str, Any]:
    """Execute scipy.stats t-test, Pearson correlation, or Chi-square test."""
    if test_type == "pearson":
        sub = df[[col_a, col_b]].dropna()
        r, p = stats.pearsonr(sub[col_a], sub[col_b])
        return {"test": "pearson_r", "statistic": round(float(r), 4), "p_value": round(float(p), 6), "significant_0_05": bool(p < 0.05), "n": len(sub)}
    if test_type == "ttest" and group_col:
        groups = df[group_col].dropna().unique()[:2]
        if len(groups) < 2:
            raise ValueError("Need at least 2 groups for t-test.")
        g1 = df.loc[df[group_col] == groups[0], col_a].dropna()
        g2 = df.loc[df[group_col] == groups[1], col_a].dropna()
        stat, p = stats.ttest_ind(g1, g2, equal_var=False)
        return {"test": f"welch_ttest ({groups[0]} vs {groups[1]})", "statistic": round(float(stat), 4), "p_value": round(float(p), 6), "significant_0_05": bool(p < 0.05)}
    if test_type == "chi2":
        ct = pd.crosstab(df[col_a], df[col_b])
        chi2, p, dof, _ = stats.chi2_contingency(ct)
        return {"test": "chi2_contingency", "statistic": round(float(chi2), 4), "p_value": round(float(p), 6), "dof": int(dof), "significant_0_05": bool(p < 0.05)}
    raise ValueError("Unsupported statistical test configuration.")
