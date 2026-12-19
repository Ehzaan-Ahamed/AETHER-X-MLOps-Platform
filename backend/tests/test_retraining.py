from __future__ import annotations


def _latest_incident(client, headers):
    incidents = client.get("/api/incidents", headers=headers).json()
    return incidents[0]["id"] if incidents else None


def test_retraining_recommendation(client, admin_headers, deployed_model):
    response = client.post(
        "/api/retraining/recommend",
        headers=admin_headers,
        json={
            "model_id": deployed_model["model_id"],
            "incident_id": _latest_incident(client, admin_headers),
            "reason": "Drift detected on production traffic",
        },
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "recommended"
    assert run["base_version_id"] == deployed_model["version_id"]


def test_challenger_training_and_acceptance(client, admin_headers, deployed_model):
    recommendation = client.post(
        "/api/retraining/recommend",
        headers=admin_headers,
        json={"model_id": deployed_model["model_id"], "reason": "Scheduled retraining check"},
    ).json()

    response = client.post(
        "/api/retraining/start",
        headers=admin_headers,
        json={"retraining_id": recommendation["id"], "tune": False, "optuna_trials": 0},
    )
    assert response.status_code == 202, response.text

    run = client.get(f"/api/retraining/{recommendation['id']}", headers=admin_headers).json()
    assert run["status"] in {"pending_approval", "completed"}, run
    assert run["challenger_version_id"] is not None
    assert run["comparison"]["metric"] == "f1"
    assert run["comparison"]["champion"] and run["comparison"]["challenger"]
    assert isinstance(run["acceptance"]["checks"], list)
    assert isinstance(run["passed_acceptance"], bool)


def test_production_model_is_never_replaced_without_approval(client, admin_headers, deployed_model):
    """A challenger exists but the active deployment must still be the old version."""
    status = client.get("/api/deployments/status", headers=admin_headers).json()
    assert status["active"] is True

    history = client.get("/api/retraining/history", headers=admin_headers).json()
    awaiting = [r for r in history if r["status"] == "pending_approval"]
    if awaiting:
        assert status["version"] == deployed_model["results"]["version"], (
            "the production version must not change before a human approves"
        )


def test_engineer_cannot_approve_but_admin_can(client, admin_headers, engineer_headers, deployed_model):
    recommendation = client.post(
        "/api/retraining/recommend",
        headers=admin_headers,
        json={"model_id": deployed_model["model_id"], "reason": "Approval permission test"},
    ).json()
    client.post(
        "/api/retraining/start",
        headers=admin_headers,
        json={"retraining_id": recommendation["id"], "tune": False, "optuna_trials": 0},
    )

    run = client.get(f"/api/retraining/{recommendation['id']}", headers=admin_headers).json()

    forbidden = client.post(
        f"/api/retraining/{recommendation['id']}/decision",
        headers=engineer_headers,
        json={"approve": True, "notes": "should not work"},
    )
    assert forbidden.status_code == 403

    decision = client.post(
        f"/api/retraining/{recommendation['id']}/decision",
        headers=admin_headers,
        json={"approve": run["status"] == "pending_approval", "notes": "reviewed"},
    )
    assert decision.status_code in (200, 409), decision.text

    if decision.status_code == 200:
        assert decision.json()["status"] in {"deployed", "rejected"}


def test_previous_version_available_for_rollback(client, admin_headers, deployed_model):
    deployments = client.get("/api/deployments", headers=admin_headers).json()
    assert len(deployments) >= 1
    active = [d for d in deployments if d["status"] == "active"]
    assert active

    rollback = client.post(f"/api/deployments/{active[0]['id']}/rollback", headers=admin_headers)
    # 409 is a valid answer when no earlier deployment exists yet.
    assert rollback.status_code in (200, 409)
