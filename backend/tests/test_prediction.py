from __future__ import annotations

from tests.conftest import churn_frame


def _records(frame, n=5):
    return frame.drop(columns=["churn"]).head(n).to_dict(orient="records")


def test_deployment_status_is_active(client, admin_headers, deployed_model):
    status = client.get("/api/deployments/status", headers=admin_headers).json()
    assert status["active"] is True
    assert status["version"] == deployed_model["results"]["version"]


def test_single_prediction(client, admin_headers, deployed_model):
    response = client.post("/api/predict", headers=admin_headers, json={"records": _records(churn_frame(), 1)})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["deployment_id"] == deployed_model["deployment"]["id"]
    assert len(body["predictions"]) == 1
    assert body["predictions"][0]["prediction"] in {"0", "1"}
    assert body["latency_ms"] >= 0


def test_batch_prediction_and_history(client, admin_headers, deployed_model):
    response = client.post("/api/predict", headers=admin_headers, json={"records": _records(churn_frame(seed=3), 25)})
    assert response.status_code == 200
    assert len(response.json()["predictions"]) == 25

    overview = client.get("/api/monitoring/overview", headers=admin_headers).json()
    assert overview["totals"]["predictions"] >= 25
    assert overview["recent_predictions"]


def test_prediction_by_explicit_version(client, admin_headers, deployed_model):
    response = client.post(
        "/api/predict",
        headers=admin_headers,
        json={"records": _records(churn_frame(), 2), "model_version_id": deployed_model["version_id"]},
    )
    assert response.status_code == 200


def test_prediction_with_unknown_feature_names_still_works(client, admin_headers, deployed_model):
    """Unknown keys are ignored; known ones are used."""
    payload = {"records": [{"monthly_spend": 80.0, "contract_type": "monthly", "unknown_field": 42}]}
    response = client.post("/api/predict", headers=admin_headers, json=payload)
    assert response.status_code == 200


def test_empty_record_set_rejected(client, admin_headers, deployed_model):
    response = client.post("/api/predict", headers=admin_headers, json={"records": []})
    assert response.status_code == 422


def test_feedback_labels_enable_live_metrics(client, admin_headers, deployed_model):
    prediction = client.post(
        "/api/predict", headers=admin_headers, json={"records": _records(churn_frame(), 6)}
    ).json()

    overview = client.get("/api/monitoring/overview", headers=admin_headers).json()
    latest_ids = [p["id"] for p in overview["recent_predictions"][:6]]
    items = [{"prediction_id": pid, "actual": 1} for pid in latest_ids]

    response = client.post("/api/predict/feedback", headers=admin_headers, json={"items": items})
    assert response.status_code == 200
    assert response.json()["updated"] == len(items)

    overview = client.get("/api/monitoring/overview", headers=admin_headers).json()
    performance = overview["performance"]
    assert performance["labelled_samples"] >= len(items)
    assert performance["metrics"]["accuracy"] >= 0
