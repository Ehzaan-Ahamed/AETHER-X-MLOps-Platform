"""End-to-end check of the complete dataset -> deployment -> monitoring chain."""
from __future__ import annotations


def test_full_lifecycle_is_present(client, admin_headers, deployed_model):
    overview = client.get("/api/monitoring/overview", headers=admin_headers).json()
    totals = overview["totals"]

    assert totals["datasets"] >= 1
    assert totals["experiments"] >= 1
    assert totals["models"] >= 1
    assert totals["model_versions"] >= 1
    assert totals["active_deployments"] >= 1
    assert totals["predictions"] >= 1
    assert totals["drift_alerts"] >= 1, "drift must have been detected on shifted traffic"
    assert totals["incidents_open"] >= 1
    assert totals["retraining_runs"] >= 1

    assert overview["active_deployment"]["model_name"]
    assert overview["drift"]["latest"]["drifted_feature_count"] >= 1
    assert overview["latency"]["p95_ms"] >= 0


def test_system_health_reports_capabilities(client):
    health = client.get("/api/system/health").json()
    assert health["status"] == "ok"
    assert health["database"]["connected"] is True
    assert "capabilities" in health
    assert health["capabilities"]["optuna"] in (True, False)


def test_public_settings_hides_secrets(client, admin_headers):
    settings = client.get("/api/system/settings", headers=admin_headers).json()
    assert "secret" not in str(settings).lower()
    assert settings["max_upload_mb"] > 0


def test_monitoring_metrics_series(client, admin_headers, deployed_model):
    series = client.get("/api/monitoring/metrics?hours=24", headers=admin_headers).json()
    assert "buckets" in series
    if series["buckets"]:
        assert len(series["buckets"]) == len(series["volume"])


def test_model_comparison(client, admin_headers, deployed_model):
    versions = client.get(f"/api/models/{deployed_model['model_id']}/versions", headers=admin_headers).json()
    ids = [v["id"] for v in versions][:2]
    if len(ids) < 2:
        ids = ids * 2
    response = client.post("/api/models/compare", headers=admin_headers, json={"version_ids": ids})
    assert response.status_code == 200
    assert response.json()["versions"]
