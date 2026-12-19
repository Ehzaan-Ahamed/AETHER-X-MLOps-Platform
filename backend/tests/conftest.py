"""Test bootstrap.

The environment is configured BEFORE importing the application so that
settings, the engine and the artifact directory all point at a temporary
SQLite database and a temporary artifact folder.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

TEST_ROOT = Path(tempfile.mkdtemp(prefix="aetherx_tests_"))
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_ROOT / 'test.db'}"
os.environ["ARTIFACT_DIR"] = str(TEST_ROOT / "artifacts")
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["MLFLOW_ENABLED"] = "false"
os.environ["ADMIN_EMAIL"] = "admin@aetherx.ai"
os.environ["ADMIN_PASSWORD"] = "Admin@12345"
os.environ["DRIFT_SHARE_THRESHOLD"] = "0.2"
os.environ["RETRAIN_MIN_IMPROVEMENT"] = "0.0"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

ADMIN_EMAIL = "admin@aetherx.ai"
ADMIN_PASSWORD = "Admin@12345"


def churn_frame(n: int = 400, seed: int = 7, drift: bool = False) -> pd.DataFrame:
    rng = np.random.default_rng(seed + (500 if drift else 0))
    tenure = rng.integers(1, 60, n)
    spend = rng.normal(96 if drift else 70, 34 if drift else 16, n).clip(5, 250)
    calls = rng.poisson(3.4 if drift else 1.4, n)
    satisfaction = rng.normal(6.0 if drift else 7.6, 1.5, n).clip(1, 10)
    contract = rng.choice(["monthly", "yearly", "two_year"], n, p=[0.6, 0.3, 0.1])
    weight = {"monthly": 0.85, "yearly": -0.15, "two_year": -0.65}
    logits = (
        -1.10
        + 0.30 * (calls - 1.6)
        - 0.40 * (satisfaction - 7.4)
        - 0.015 * (tenure - 36)
        + np.array([weight[c] for c in contract])
    )
    churn = (rng.random(n) < 1 / (1 + np.exp(-logits))).astype(int)
    return pd.DataFrame(
        {
            "tenure_months": tenure,
            "monthly_spend": spend.round(2),
            "support_calls": calls,
            "satisfaction_score": satisfaction.round(2),
            "contract_type": contract,
            "churn": churn,
        }
    )


def house_frame(n: int = 300, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    area = rng.normal(1400, 400, n).clip(400, 4000)
    bedrooms = rng.integers(1, 6, n)
    age = rng.integers(0, 40, n)
    tier = rng.choice(["tier_1", "tier_2", "tier_3"], n)
    premium = {"tier_1": 1.0, "tier_2": 0.55, "tier_3": 0.2}
    price = (
        2600 * area + 240000 * bedrooms - 9000 * age
        + np.array([premium[t] for t in tier]) * 850000 + rng.normal(0, 200000, n)
    ).clip(300000, None)
    return pd.DataFrame(
        {
            "area_sqft": area.round(0),
            "bedrooms": bedrooms,
            "age_years": age,
            "location_tier": tier,
            "price": price.round(0),
        }
    )


def csv_bytes(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8")


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_headers(client) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def engineer_headers(client) -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={
            "email": "engineer@aetherx.ai",
            "password": "Engineer@12345",
            "full_name": "Test Engineer",
            "role": "ml_engineer",
        },
    )
    if response.status_code == 409:
        response = client.post(
            "/api/auth/login", json={"email": "engineer@aetherx.ai", "password": "Engineer@12345"}
        )
    assert response.status_code in (200, 201), response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def uploaded_dataset(client, admin_headers) -> dict:
    response = client.post(
        "/api/datasets/upload",
        headers=admin_headers,
        files={"file": ("churn_train.csv", csv_bytes(churn_frame()), "text/csv")},
        data={"name": "Churn Train"},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture(scope="session")
def deployed_model(client, admin_headers, uploaded_dataset) -> dict:
    """Train a fast decision tree, deploy it, and return the identifiers."""
    response = client.post(
        "/api/training/start",
        headers=admin_headers,
        json={
            "dataset_id": uploaded_dataset["id"],
            "task_type": "classification",
            "target_column": "churn",
            "algorithms": ["decision_tree", "logistic_regression"],
            "primary_metric": "f1",
            "tune": False,
            "optuna_trials": 0,
            "model_name": "Churn Model",
        },
    )
    assert response.status_code == 202, response.text
    experiment_id = response.json()["id"]

    status = client.get(f"/api/training/{experiment_id}/status", headers=admin_headers).json()
    assert status["status"] == "completed", status

    results = client.get(f"/api/training/{experiment_id}/results", headers=admin_headers).json()["results"]
    version_id = results["model_version_id"]

    deployment = client.post(
        "/api/deployments", headers=admin_headers, json={"model_version_id": version_id, "notes": "test rollout"}
    )
    assert deployment.status_code == 201, deployment.text

    return {
        "experiment_id": experiment_id,
        "results": results,
        "version_id": version_id,
        "model_id": results["model_id"],
        "deployment": deployment.json(),
    }
