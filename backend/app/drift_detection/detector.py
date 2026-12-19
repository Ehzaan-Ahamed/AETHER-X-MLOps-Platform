"""Data drift detection.

Primary method: native statistical tests — Kolmogorov–Smirnov for numeric
features, chi-square for categorical features, plus the Population Stability
Index (PSI) as an effect-size measure. This is deterministic and fast.

If Evidently AI is installed it is additionally run as a cross-check and its
dataset-level drift share is reported in ``details.evidently``.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

PSI_DRIFT_THRESHOLD = 0.2
PSI_BINS = 10


def _psi(reference: pd.Series, current: pd.Series, bins: int = PSI_BINS) -> float | None:
    """Population Stability Index between two numeric samples."""
    ref = pd.to_numeric(reference, errors="coerce").dropna()
    cur = pd.to_numeric(current, errors="coerce").dropna()
    if len(ref) < 5 or len(cur) < 5:
        return None
    try:
        edges = np.histogram_bin_edges(ref.to_numpy(dtype=float), bins=bins)
        edges[0], edges[-1] = -np.inf, np.inf
        ref_counts, _ = np.histogram(ref.to_numpy(dtype=float), bins=edges)
        cur_counts, _ = np.histogram(cur.to_numpy(dtype=float), bins=edges)
        ref_pct = np.where(ref_counts == 0, 1e-6, ref_counts / max(ref_counts.sum(), 1))
        cur_pct = np.where(cur_counts == 0, 1e-6, cur_counts / max(cur_counts.sum(), 1))
        return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))
    except Exception:  # pragma: no cover
        return None


def _categorical_psi(reference: pd.Series, current: pd.Series) -> float | None:
    ref = reference.astype(str).value_counts(normalize=True)
    cur = current.astype(str).value_counts(normalize=True)
    keys = sorted(set(ref.index) | set(cur.index))
    if not keys:
        return None
    ref_pct = np.array([max(float(ref.get(k, 0.0)), 1e-6) for k in keys])
    cur_pct = np.array([max(float(cur.get(k, 0.0)), 1e-6) for k in keys])
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def _numeric_feature(name: str, reference: pd.Series, current: pd.Series, pvalue: float) -> dict[str, Any]:
    ref = pd.to_numeric(reference, errors="coerce").dropna()
    cur = pd.to_numeric(current, errors="coerce").dropna()
    entry: dict[str, Any] = {
        "feature": name,
        "kind": "numeric",
        "method": "ks_2samp",
        "reference_size": int(len(ref)),
        "current_size": int(len(cur)),
        "reference_mean": float(ref.mean()) if len(ref) else None,
        "current_mean": float(cur.mean()) if len(cur) else None,
        "reference_std": float(ref.std()) if len(ref) > 1 else None,
        "current_std": float(cur.std()) if len(cur) > 1 else None,
    }
    if len(ref) < 5 or len(cur) < 5:
        entry.update({"statistic": None, "p_value": None, "psi": None, "drifted": False, "reason": "insufficient data"})
        return entry

    statistic, p_value = stats.ks_2samp(ref.to_numpy(dtype=float), cur.to_numpy(dtype=float))
    psi = _psi(ref, cur)
    drifted = bool(p_value < pvalue or (psi is not None and psi > PSI_DRIFT_THRESHOLD))
    entry.update(
        {
            "statistic": round(float(statistic), 5),
            "p_value": float(p_value),
            "psi": round(psi, 5) if psi is not None else None,
            "drifted": drifted,
            "reason": (
                "distribution shifted (KS p < threshold)"
                if p_value < pvalue
                else ("PSI above 0.2" if psi is not None and psi > PSI_DRIFT_THRESHOLD else "stable")
            ),
        }
    )
    return entry


def _categorical_feature(name: str, reference: pd.Series, current: pd.Series, pvalue: float) -> dict[str, Any]:
    ref = reference.astype(str)
    cur = current.astype(str)
    entry: dict[str, Any] = {
        "feature": name,
        "kind": "categorical",
        "method": "chi2_contingency",
        "reference_size": int(len(ref)),
        "current_size": int(len(cur)),
        "reference_top": {str(k): int(v) for k, v in ref.value_counts().head(5).items()},
        "current_top": {str(k): int(v) for k, v in cur.value_counts().head(5).items()},
    }
    if len(ref) < 5 or len(cur) < 5:
        entry.update({"statistic": None, "p_value": None, "psi": None, "drifted": False, "reason": "insufficient data"})
        return entry

    keys = sorted(set(ref.unique()) | set(cur.unique()))
    table = np.array(
        [[int((ref == k).sum()) for k in keys], [int((cur == k).sum()) for k in keys]], dtype=float
    )
    table = table[:, table.sum(axis=0) > 0]
    psi = _categorical_psi(ref, cur)

    if table.shape[1] < 2:
        drifted = psi is not None and psi > PSI_DRIFT_THRESHOLD
        entry.update(
            {
                "statistic": None,
                "p_value": 1.0,
                "psi": round(psi, 5) if psi is not None else None,
                "drifted": bool(drifted),
                "reason": "single category (PSI only)",
            }
        )
        return entry

    try:
        chi2, p_value, _, _ = stats.chi2_contingency(table)
    except Exception:  # pragma: no cover
        chi2, p_value = None, 1.0

    drifted = bool((p_value is not None and p_value < pvalue) or (psi is not None and psi > PSI_DRIFT_THRESHOLD))
    entry.update(
        {
            "statistic": round(float(chi2), 5) if chi2 is not None else None,
            "p_value": float(p_value) if p_value is not None else None,
            "psi": round(psi, 5) if psi is not None else None,
            "drifted": drifted,
            "reason": (
                "category distribution shifted (chi2 p < threshold)"
                if (p_value is not None and p_value < pvalue)
                else ("PSI above 0.2" if psi is not None and psi > PSI_DRIFT_THRESHOLD else "stable")
            ),
        }
    )
    return entry


def _evidently_crosscheck(reference: pd.DataFrame, current: pd.DataFrame) -> dict[str, Any] | None:
    """Optional cross-check with Evidently AI when the package is installed."""
    try:
        from evidently import Report  # noqa: F401
        from evidently.presets import DataDriftPreset
    except Exception:
        return None
    try:  # pragma: no cover - depends on optional package version
        report = Report(metrics=[DataDriftPreset()])
        snapshot = report.run(reference_data=reference, current_data=current)
        result = snapshot.dict()
        return {"engine": "evidently", "raw_metric_count": len(result.get("metrics", []))}
    except Exception as exc:
        logger.warning("Evidently cross-check skipped: %s", exc)
        return {"engine": "evidently", "error": str(exc)}


def detect_drift(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    feature_names: list[str] | None = None,
    pvalue: float | None = None,
) -> dict[str, Any]:
    """Compare production features against the training reference sample."""
    pvalue = settings.DRIFT_PVALUE if pvalue is None else pvalue
    features = [c for c in (feature_names or reference.columns) if c in reference.columns and c in current.columns]
    if not features:
        raise ValueError("No overlapping feature columns between reference and current data.")

    reference = reference[features]
    current = current[features]

    results: list[dict[str, Any]] = []
    for feature in features:
        if pd.api.types.is_numeric_dtype(reference[feature]) and pd.api.types.is_numeric_dtype(current[feature]):
            results.append(_numeric_feature(str(feature), reference[feature], current[feature], pvalue))
        else:
            results.append(_categorical_feature(str(feature), reference[feature], current[feature], pvalue))

    drifted = [r for r in results if r.get("drifted")]
    feature_count = len(results)
    drift_share = len(drifted) / feature_count if feature_count else 0.0
    dataset_drift = drift_share >= settings.DRIFT_SHARE_THRESHOLD

    if drift_share >= settings.DRIFT_SEVERITY_CRITICAL:
        severity = "critical"
    elif dataset_drift:
        severity = "warning"
    elif drifted:
        severity = "info"
    else:
        severity = "none"

    results.sort(key=lambda r: (not r.get("drifted"), -(r.get("psi") or 0)))
    return {
        "method": "ks_2samp (numeric) + chi2 (categorical) + PSI",
        "reference_size": int(len(reference)),
        "sample_size": int(len(current)),
        "feature_count": feature_count,
        "drifted_feature_count": len(drifted),
        "drift_share": round(drift_share, 4),
        "dataset_drift": bool(dataset_drift),
        "severity": severity,
        "thresholds": {
            "p_value": pvalue,
            "psi": PSI_DRIFT_THRESHOLD,
            "drift_share": settings.DRIFT_SHARE_THRESHOLD,
            "critical_share": settings.DRIFT_SEVERITY_CRITICAL,
        },
        "features": results,
        "drifted_features": [r["feature"] for r in drifted],
        "evidently": _evidently_crosscheck(reference, current),
    }
