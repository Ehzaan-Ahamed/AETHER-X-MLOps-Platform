"""Algorithm registry and Optuna search spaces.

XGBoost is optional at runtime: if the wheel is not installed the remaining
Scikit-learn algorithms still work and the UI simply does not offer XGBoost.
"""
from __future__ import annotations

import inspect
from typing import Any, Callable

from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

try:  # optional dependency
    from xgboost import XGBClassifier, XGBRegressor

    XGBOOST_AVAILABLE = True
except Exception:  # pragma: no cover - depends on the environment
    XGBClassifier = XGBRegressor = None  # type: ignore[assignment]
    XGBOOST_AVAILABLE = False


ALGORITHM_LABELS: dict[str, str] = {
    "logistic_regression": "Logistic Regression",
    "linear_regression": "Linear Regression",
    "decision_tree": "Decision Tree",
    "random_forest": "Random Forest",
    "svm": "Support Vector Machine",
    "xgboost": "XGBoost",
}

CLASSIFICATION_ALGORITHMS = ["logistic_regression", "decision_tree", "random_forest", "svm"]
REGRESSION_ALGORITHMS = ["linear_regression", "decision_tree", "random_forest"]
if XGBOOST_AVAILABLE:
    CLASSIFICATION_ALGORITHMS.append("xgboost")
    REGRESSION_ALGORITHMS.append("xgboost")


def available_algorithms(task_type: str) -> list[str]:
    return list(CLASSIFICATION_ALGORITHMS if task_type == "classification" else REGRESSION_ALGORITHMS)


def label_for(name: str) -> str:
    return ALGORITHM_LABELS.get(name, name.replace("_", " ").title())


def _compatible(cls: Any, params: dict[str, Any]) -> dict[str, Any]:
    """Drop parameters the installed Scikit-learn version no longer accepts.

    Scikit-learn occasionally renames or removes hyper-parameters between
    releases; filtering by signature keeps tuning working on any version.
    """
    try:
        accepted = set(inspect.signature(cls.__init__).parameters)
    except (TypeError, ValueError):  # pragma: no cover
        return params
    accepted.discard("self")
    if "kwargs" in accepted:
        return params
    return {key: value for key, value in params.items() if key in accepted}


def build_estimator(
    name: str,
    task_type: str,
    params: dict[str, Any] | None = None,
    random_state: int = 42,
    n_classes: int = 2,
) -> Any:
    """Instantiate an estimator (not yet wrapped in a pipeline)."""
    params = dict(params or {})
    classification = task_type == "classification"

    if name == "logistic_regression":
        cls = LogisticRegression
        return cls(
            **_compatible(
                cls,
                {
                    "max_iter": 1000,
                    "random_state": random_state,
                    "class_weight": "balanced" if classification else None,
                    **params,
                },
            )
        )
    if name == "linear_regression":
        return LinearRegression(**_compatible(LinearRegression, params))
    if name == "decision_tree":
        cls = DecisionTreeClassifier if classification else DecisionTreeRegressor
        return cls(**_compatible(cls, {"random_state": random_state, **params}))
    if name == "random_forest":
        cls = RandomForestClassifier if classification else RandomForestRegressor
        extra: dict[str, Any] = {"n_jobs": -1, "random_state": random_state}
        if classification:
            extra["class_weight"] = "balanced"
        return cls(**_compatible(cls, {**extra, **params}))
    if name == "svm":
        return SVC(**_compatible(SVC, {"probability": True, "random_state": random_state, **params}))
    if name == "xgboost":
        if not XGBOOST_AVAILABLE:  # pragma: no cover
            raise RuntimeError("XGBoost is not installed in this environment.")
        if classification:
            cls = XGBClassifier
            return cls(
                **_compatible(
                    cls,
                    {
                        "random_state": random_state,
                        "eval_metric": "logloss",
                        "n_jobs": -1,
                        "tree_method": "hist",
                        **params,
                    },
                )
            )
        return XGBRegressor(
            **_compatible(
                XGBRegressor,
                {"random_state": random_state, "n_jobs": -1, "tree_method": "hist", **params},
            )
        )
    raise ValueError(f"Unknown algorithm '{name}'.")


def _tree_space(trial, classification: bool) -> dict[str, Any]:
    return {
        "max_depth": trial.suggest_int("max_depth", 3, 20),
        "min_samples_split": trial.suggest_int("min_samples_split", 2, 20),
        "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 10),
        **(
            {"criterion": trial.suggest_categorical("criterion", ["gini", "entropy"])}
            if classification
            else {"criterion": trial.suggest_categorical("criterion", ["squared_error", "friedman_mse"])}
        ),
    }


def _forest_space(trial, classification: bool) -> dict[str, Any]:
    return {
        "n_estimators": trial.suggest_int("n_estimators", 100, 400, step=50),
        "max_depth": trial.suggest_int("max_depth", 4, 24),
        "min_samples_split": trial.suggest_int("min_samples_split", 2, 15),
        "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 8),
        "max_features": trial.suggest_categorical("max_features", ["sqrt", "log2", None]),
    }


def suggest_params(name: str, trial, task_type: str) -> dict[str, Any]:
    """Optuna search space per algorithm."""
    classification = task_type == "classification"
    if name == "logistic_regression":
        return {
            "C": trial.suggest_float("C", 1e-3, 20.0, log=True),
            "solver": trial.suggest_categorical("solver", ["lbfgs", "liblinear"]),
        }
    if name == "decision_tree":
        return _tree_space(trial, classification)
    if name == "random_forest":
        return _forest_space(trial, classification)
    if name == "svm":
        return {
            "C": trial.suggest_float("C", 1e-2, 50.0, log=True),
            "gamma": trial.suggest_categorical("gamma", ["scale", "auto"]),
            "kernel": trial.suggest_categorical("kernel", ["rbf", "linear"]),
        }
    if name == "xgboost":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 400, step=50),
            "max_depth": trial.suggest_int("max_depth", 3, 12),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10.0, log=True),
        }
    if name == "linear_regression":
        return {"fit_intercept": trial.suggest_categorical("fit_intercept", [True, False])}
    return {}


DEFAULT_PARAMS: dict[str, dict[str, Any]] = {
    "logistic_regression": {"C": 1.0},
    "linear_regression": {},
    "decision_tree": {"max_depth": 8, "min_samples_leaf": 2},
    "random_forest": {"n_estimators": 200, "max_depth": 12, "min_samples_leaf": 1},
    "svm": {"C": 1.0, "kernel": "rbf", "gamma": "scale"},
    "xgboost": {"n_estimators": 200, "max_depth": 6, "learning_rate": 0.1},
}


def param_builder(name: str, task_type: str) -> Callable[[Any], dict[str, Any]]:
    return lambda trial: suggest_params(name, trial, task_type)
