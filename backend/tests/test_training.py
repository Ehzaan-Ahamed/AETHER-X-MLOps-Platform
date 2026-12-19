from __future__ import annotations

from tests.conftest import csv_bytes, house_frame


def test_classification_training_registers_a_model(client, admin_headers, deployed_model):
    results = deployed_model["results"]
    assert results["task_type"] == "classification"
    assert results["candidates"], "at least one candidate must be evaluated"
    assert all(c["status"] == "completed" for c in results["candidates"])
    best = results["best"]
    assert best["metrics"]["accuracy"] >= 0
    assert "confusion_matrix" in best["metrics"]
    assert results["primary_metric"] == "f1"

    models = client.get("/api/models", headers=admin_headers).json()
    assert any(m["id"] == deployed_model["model_id"] for m in models)

    versions = client.get(f"/api/models/{deployed_model['model_id']}/versions", headers=admin_headers).json()
    assert versions and versions[0]["role"] == "champion"


def test_trained_model_is_actually_usable(client, admin_headers, deployed_model):
    """Guards against a degenerate pipeline that predicts a single class."""
    metrics = deployed_model["results"]["best"]["metrics"]
    assert metrics["f1"] > 0.3, f"model is degenerate: {metrics}"
    matrix = metrics["confusion_matrix"]
    predicted_classes = sum(1 for row in matrix if sum(row) > 0)
    assert predicted_classes >= 1
    assert metrics["labels"] == ["0", "1"]


def test_regression_training_uses_regression_metrics(client, admin_headers):
    frame = house_frame(n=250)
    dataset = client.post(
        "/api/datasets/upload",
        headers=admin_headers,
        files={"file": ("houses.csv", csv_bytes(frame), "text/csv")},
        data={"name": "House Prices"},
    ).json()

    response = client.post(
        "/api/training/start",
        headers=admin_headers,
        json={
            "dataset_id": dataset["id"],
            "task_type": "regression",
            "target_column": "price",
            "algorithms": ["random_forest"],
            "primary_metric": "rmse",
            "tune": False,
            "optuna_trials": 0,
            "model_name": "House Price Model",
        },
    )
    assert response.status_code == 202, response.text
    experiment_id = response.json()["id"]

    status = client.get(f"/api/training/{experiment_id}/status", headers=admin_headers).json()
    assert status["status"] == "completed", status

    metrics = status["results"]["best"]["metrics"]
    assert {"mae", "mse", "rmse", "r2"} <= set(metrics)
    assert "accuracy" not in metrics, "accuracy must never be used for regression"


def test_invalid_metric_for_task_is_rejected(client, admin_headers, uploaded_dataset):
    response = client.post(
        "/api/training/start",
        headers=admin_headers,
        json={
            "dataset_id": uploaded_dataset["id"],
            "task_type": "classification",
            "target_column": "churn",
            "primary_metric": "rmse",
        },
    )
    assert response.status_code == 400
    assert "not valid for classification" in response.json()["detail"]


def test_unknown_target_column_is_rejected(client, admin_headers, uploaded_dataset):
    response = client.post(
        "/api/training/start",
        headers=admin_headers,
        json={
            "dataset_id": uploaded_dataset["id"],
            "task_type": "classification",
            "target_column": "no_such_column",
        },
    )
    assert response.status_code == 400


def test_training_options_endpoint(client, admin_headers):
    options = client.get("/api/training/options", headers=admin_headers).json()
    assert options["classification"]["algorithms"]
    assert "f1" in options["classification"]["metrics"]
    assert "rmse" in options["regression"]["metrics"]
