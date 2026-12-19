from __future__ import annotations

from tests.conftest import churn_frame


def test_drift_detection_on_shifted_traffic(client, admin_headers, deployed_model):
    drifted = churn_frame(n=120, drift=True).drop(columns=["churn"])
    records = drifted.to_dict(orient="records")
    for start in range(0, len(records), 60):
        response = client.post("/api/predict", headers=admin_headers, json={"records": records[start : start + 60]})
        assert response.status_code == 200

    response = client.post("/api/monitoring/drift/run", headers=admin_headers, json={"window_size": 400})
    assert response.status_code == 200, response.text
    report = response.json()

    assert report["feature_count"] > 0
    assert 0.0 <= report["drift_share"] <= 1.0
    assert report["dataset_drift"] is True, f"expected drift on shifted data, got {report['drift_share']}"
    assert report["drifted_feature_count"] > 0
    assert report["severity"] in {"warning", "critical"}
    assert report["details"]["features"][0]["method"] in {"ks_2samp", "chi2_contingency"}


def test_drift_creates_an_incident(client, admin_headers, deployed_model):
    incidents = client.get("/api/incidents", headers=admin_headers).json()
    drift_incidents = [i for i in incidents if i["category"] == "data_drift"]
    assert drift_incidents, "a data-drift incident must be opened automatically"
    incident = drift_incidents[0]
    assert incident["severity"] in {"warning", "critical"}
    assert incident["evidence"]["drifted_features"]
    assert "retraining" in incident["recommendation"].lower()


def test_drift_history_and_report_listing(client, admin_headers):
    history = client.get("/api/monitoring/drift", headers=admin_headers).json()
    assert history and history[0]["method"]

    reports = client.get("/api/reports", headers=admin_headers).json()
    assert any(r["id"] == "drift_reports" for r in reports)


def test_drift_requires_production_traffic(client, admin_headers, deployed_model):
    """A brand new deployment with no predictions must fail cleanly, not crash."""
    response = client.post("/api/monitoring/drift/run", headers=admin_headers, json={"window_size": 500})
    assert response.status_code in (200, 409)


def test_incident_status_transitions(client, admin_headers):
    incidents = client.get("/api/incidents", headers=admin_headers).json()
    incident_id = incidents[0]["id"]

    response = client.patch(
        f"/api/incidents/{incident_id}",
        headers=admin_headers,
        json={"status": "investigating", "notes": "Looking at the drifted features"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "investigating"

    narrative = client.get(f"/api/incidents/{incident_id}/narrative", headers=admin_headers).json()
    assert narrative["narrative"]
    assert narrative["source"] in {"llm", "deterministic"}

    assert client.patch(
        f"/api/incidents/{incident_id}", headers=admin_headers, json={"status": "nonsense"}
    ).status_code == 422
