"""Dataset loading, automatic profiling and leakage-safe preprocessing."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
MAX_CATEGORY_CARDINALITY = 60          # above this a column is treated as high-cardinality text
SAMPLE_ROWS_FOR_PROFILE = 5000


def load_dataframe(path: str | Path) -> pd.DataFrame:
    """Read a CSV or Excel file with sensible, explicit options."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '{suffix}'. Use CSV or Excel.")
    if suffix == ".csv":
        return pd.read_csv(path)
    return pd.read_excel(path)


def _jsonable(value: Any) -> Any:
    """Convert numpy/pandas scalars so the value can be stored as JSON."""
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if np.isnan(value) or np.isinf(value):
            return None
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float) and (np.isnan(value) or np.isinf(value)):
        return None
    return value


def split_column_types(df: pd.DataFrame) -> tuple[list[str], list[str]]:
    """Return (numeric_columns, categorical_columns)."""
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique(dropna=True) > 2]
    categorical = [c for c in df.columns if c not in numeric]
    return numeric, categorical


def infer_task_type(series: pd.Series) -> str:
    """Guess classification vs regression from the target column."""
    if not pd.api.types.is_numeric_dtype(series):
        return "classification"
    unique = series.nunique(dropna=True)
    if unique <= 20 and float(unique) / max(len(series), 1) < 0.2:
        return "classification"
    return "regression"


def analyze_dataframe(df: pd.DataFrame, target_column: str | None = None) -> dict[str, Any]:
    """Full dataset profile used by the Dataset Intelligence Engine."""
    n_rows, n_columns = int(df.shape[0]), int(df.shape[1])
    numeric_cols, categorical_cols = split_column_types(df)

    missing = {str(c): int(df[c].isna().sum()) for c in df.columns}
    missing_pct = {str(c): round(float(df[c].isna().mean() * 100), 2) for c in df.columns}
    duplicate_rows = int(df.duplicated().sum())

    outliers: dict[str, Any] = {}
    for column in numeric_cols:
        series = df[column].dropna()
        if series.empty:
            continue
        q1, q3 = series.quantile(0.25), series.quantile(0.75)
        iqr = float(q3 - q1)
        if iqr <= 0:
            continue
        low, high = float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)
        count = int(((series < low) | (series > high)).sum())
        if count:
            outliers[str(column)] = {
                "count": count,
                "percentage": round(count / len(series) * 100, 2),
                "lower_bound": round(low, 4),
                "upper_bound": round(high, 4),
            }

    distributions: dict[str, Any] = {}
    for column in numeric_cols[:20]:
        series = df[column].dropna()
        if series.empty:
            continue
        distributions[str(column)] = {
            "mean": _jsonable(series.mean()),
            "std": _jsonable(series.std()),
            "min": _jsonable(series.min()),
            "p25": _jsonable(series.quantile(0.25)),
            "median": _jsonable(series.median()),
            "p75": _jsonable(series.quantile(0.75)),
            "max": _jsonable(series.max()),
            "histogram": [int(v) for v in np.histogram(series.to_numpy(dtype=float), bins=10)[0]],
        }

    top_categories: dict[str, Any] = {}
    for column in categorical_cols[:20]:
        counts = df[column].astype(str).value_counts().head(8)
        top_categories[str(column)] = {str(k): int(v) for k, v in counts.items()}

    correlation: dict[str, Any] = {"columns": [], "matrix": []}
    if len(numeric_cols) >= 2:
        corr_cols = numeric_cols[:15]
        corr = df[corr_cols].corr(numeric_only=True).fillna(0.0).round(4)
        correlation = {
            "columns": [str(c) for c in corr_cols],
            "matrix": [[float(v) for v in row] for row in corr.to_numpy()],
        }

    column_info = []
    for column in df.columns:
        series = df[column]
        entry = {
            "name": str(column),
            "dtype": str(series.dtype),
            "kind": "numeric" if column in numeric_cols else "categorical",
            "missing": int(series.isna().sum()),
            "missing_pct": round(float(series.isna().mean() * 100), 2),
            "unique": int(series.nunique(dropna=True)),
        }
        if column in numeric_cols:
            entry["min"] = _jsonable(series.min())
            entry["max"] = _jsonable(series.max())
            entry["mean"] = _jsonable(series.mean())
        else:
            mode = series.astype(str).mode()
            entry["top_value"] = str(mode.iloc[0]) if not mode.empty else None
        column_info.append(entry)

    # ---- quality score (0-100) -------------------------------------------- #
    score = 100.0
    if n_rows and n_columns:
        missing_ratio = float(df.isna().to_numpy().mean())
        score -= min(40.0, missing_ratio * 100)
        score -= min(15.0, duplicate_rows / max(n_rows, 1) * 100)
        empty_columns = int(sum(1 for c in df.columns if df[c].isna().all()))
        score -= min(15.0, empty_columns * 5)
        constant_columns = int(sum(1 for c in df.columns if df[c].nunique(dropna=True) <= 1))
        score -= min(10.0, constant_columns * 2)
        if outliers:
            score -= min(10.0, len(outliers) * 1.5)
    quality_score = round(max(0.0, min(100.0, score)), 2)

    recommendations: list[str] = []
    for column, count in missing.items():
        if count:
            pct = missing_pct[column]
            if pct > 40:
                recommendations.append(
                    f"Column '{column}' is {pct}% missing — consider dropping it or collecting more data."
                )
            else:
                recommendations.append(
                    f"Column '{column}' has {count} missing value(s) — impute (median for numeric, mode for categorical)."
                )
    if duplicate_rows:
        recommendations.append(f"Remove or investigate {duplicate_rows} duplicate row(s).")
    for column, info in outliers.items():
        recommendations.append(
            f"'{column}' has {info['count']} outlier(s) ({info['percentage']}%) — cap, transform or verify them."
        )
    high_card = [c for c in categorical_cols if df[c].nunique(dropna=True) > MAX_CATEGORY_CARDINALITY]
    for column in high_card:
        recommendations.append(
            f"'{column}' has high cardinality ({df[column].nunique()} values) — target-encode or drop it."
        )
    constant = [c for c in df.columns if df[c].nunique(dropna=True) <= 1]
    for column in constant:
        recommendations.append(f"'{column}' is constant — it carries no signal; drop it before training.")
    if not recommendations:
        recommendations.append("No blocking data-quality issues detected. The dataset is ready for training.")

    task_hint = None
    target_profile = None
    if target_column and target_column in df.columns:
        target = df[target_column]
        task_hint = infer_task_type(target)
        target_profile = {
            "column": target_column,
            "inferred_task_type": task_hint,
            "unique_values": int(target.nunique(dropna=True)),
            "missing": int(target.isna().sum()),
        }
        if task_hint == "classification":
            counts = target.astype(str).value_counts().head(10)
            target_profile["class_distribution"] = {str(k): int(v) for k, v in counts.items()}
            if len(counts) > 1:
                imbalance = float(counts.max() / max(counts.min(), 1))
                if imbalance > 3:
                    target_profile["imbalance_ratio"] = round(imbalance, 2)
                    recommendations.append(
                        f"Target classes are imbalanced (ratio {imbalance:.1f}:1) — use class weights or resampling."
                    )

    return {
        "n_rows": n_rows,
        "n_columns": n_columns,
        "numeric_columns": [str(c) for c in numeric_cols],
        "categorical_columns": [str(c) for c in categorical_cols],
        "missing_total": int(df.isna().sum().sum()),
        "missing_by_column": missing,
        "missing_pct_by_column": missing_pct,
        "duplicate_rows": duplicate_rows,
        "outliers": outliers,
        "distributions": distributions,
        "top_categories": top_categories,
        "correlation": correlation,
        "columns": column_info,
        "quality": {"score": quality_score, "grade": _grade(quality_score)},
        "recommendations": recommendations,
        "target": target_profile,
        "preview": {
            "columns": [str(c) for c in df.columns],
            "rows": [
                {str(k): _jsonable(v) for k, v in row.items()}
                for row in df.head(10).to_dict(orient="records")
            ],
        },
    }


def _grade(score: float) -> str:
    if score >= 85:
        return "excellent"
    if score >= 70:
        return "good"
    if score >= 50:
        return "fair"
    return "poor"


def prune_features(X: pd.DataFrame, max_cardinality: int = MAX_CATEGORY_CARDINALITY) -> tuple[pd.DataFrame, list[str]]:
    """Drop columns that cannot generalise: constants, unique IDs, huge cardinality.

    Returns (kept_frame, dropped_column_names). Everything dropped is reported
    back to the user through the experiment results — nothing is silent.
    """
    dropped: list[str] = []
    for column in list(X.columns):
        series = X[column]
        unique = int(series.nunique(dropna=True))
        if unique <= 1:
            dropped.append(str(column))
            continue
        if pd.api.types.is_numeric_dtype(series):
            # A numeric column that is unique on every row behaves like an ID.
            if unique >= len(series) and len(series) > 20:
                dropped.append(str(column))
            continue
        if unique > max_cardinality:
            dropped.append(str(column))
    return X.drop(columns=[c for c in dropped if c in X.columns]), dropped


def build_preprocessor(X: pd.DataFrame) -> ColumnTransformer:
    """ColumnTransformer fitted ONLY on training data (prevents leakage)."""
    numeric_cols, categorical_cols = split_column_types(X)
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    transformers = []
    if numeric_cols:
        transformers.append(("num", numeric_pipeline, numeric_cols))
    if categorical_cols:
        transformers.append(("cat", categorical_pipeline, categorical_cols))
    if not transformers:
        raise ValueError("No usable feature columns found in the dataset.")
    return ColumnTransformer(transformers=transformers, remainder="drop", verbose_feature_names_out=False)


def build_schema_info(X: pd.DataFrame) -> dict[str, Any]:
    """Feature schema stored with the model so predictions can be validated."""
    numeric_cols, categorical_cols = split_column_types(X)
    info: dict[str, Any] = {"numeric": {}, "categorical": {}, "feature_names": [str(c) for c in X.columns]}
    for column in numeric_cols:
        series = X[column]
        info["numeric"][str(column)] = {
            "min": _jsonable(series.min()),
            "max": _jsonable(series.max()),
            "mean": _jsonable(series.mean()),
            "median": _jsonable(series.median()),
        }
    for column in categorical_cols:
        info["categorical"][str(column)] = sorted(
            {str(v) for v in X[column].dropna().unique().tolist()}
        )[:100]
    return info
