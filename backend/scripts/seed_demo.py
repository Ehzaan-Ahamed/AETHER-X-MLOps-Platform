"""Drive the whole AETHER-X workflow through the real HTTP API.

Prerequisites: the backend is running (uvicorn app.main:app --port 8000).

    python scripts/seed_demo.py --base-url http://localhost:8000

Steps: register/login -> upload dataset -> train -> deploy -> predict ->
drift (using the drifted dataset) -> incident -> retraining -> approve.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "sample_data"


def step(message: str) -> None:
    print(f"\n=== {message} ===")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--email", default="admin@aetherx.ai")
    parser.add_argument("--password", default="Admin@12345")
    parser.add_argument("--demo-email", default="demo@aetherx.ai")
    args = parser.parse_args()

    api = args.base_url.rstrip("/") + "/api"
    client = httpx.Client(timeout=180.0)

    step("Authenticate")
    response = client.post(f"{api}/auth/login", json={"email": args.email, "password": args.password})
    if response.status_code != 200:
        # Fall back to a normal ML-engineer account (deploy/approve steps then need an admin).
        response = client.post(
            f"{api}/auth/register",
            json={"email": args.demo_email, "password": "Demo@12345", "full_name": "Demo Engineer", "role": "ml_engineer"},
        )
        if response.status_code == 409:
            response = client.post(
                f"{api}/auth/login", json={"email": args.demo_email, "password": "Demo@12345"}
            )
    response.raise_for_status()
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("authenticated as", response.json()["user"]["email"], f"({response.json()['user']['role']})")

    step("Upload the churn dataset")
    csv_path = SAMPLE / "customer_churn.csv"
    if not csv_path.exists():
        print("sample data missing — run scripts/generate_sample_data.py first", file=sys.stderr)
        return 1
    with csv_path.open("rb") as handle:
        response = client.post(
            f"{api}/datasets/upload",
            headers=headers,
            files={"file": (csv_path.name, handle, "text/csv")},
            data={"name": "Customer Churn"},
        )
    response.raise_for_status()
    dataset = response.json()
    print(f"dataset #{dataset['id']}: {dataset['n_rows']} rows x {dataset['n_columns']} columns, "
          f"quality {dataset['analysis']['quality']['score']}")

    step("Train models")
    response = client.post(
        f"{api}/training/start",
        headers=headers,
        json={
            "dataset_id": dataset["id"],
            "task_type": "classification",
            "target_column": "churn",
            "primary_metric": "f1",
            "tune": True,
            "optuna_trials": 5,
            "model_name": "Customer Churn",
        },
    )
    response.raise_for_status()
    experiment_id = response.json()["id"]
    for _ in range(180):
        status = client.get(f"{api}/training/{experiment_id}/status", headers=headers).json()
        print(f"  {status['progress']:>3}%  {status['stage_message']}")
        if status["status"] in {"completed", "failed"}:
            break
        time.sleep(2)
    if status["status"] != "completed":
        print("training failed:", status.get("error_message"), file=sys.stderr)
        return 1
    results = client.get(f"{api}/training/{experiment_id}/results", headers=headers).json()["results"]
    best = results["best"]
    print(f"best: {best['label']} — {results['primary_metric']} = {best['primary_value']:.4f}")

    step("Deploy the best version")
    version_id = results["model_version_id"]
    response = client.post(
        f"{api}/deployments", headers=headers, json={"model_version_id": version_id, "notes": "demo rollout"}
    )
    response.raise_for_status()
    deployment = response.json()
    print(f"deployment #{deployment['id']} active")

    step("Send production predictions (drifting batch)")
    drifted = pd.read_csv(SAMPLE / "customer_churn_drifted.csv").drop(columns=["churn", "customer_id"])
    records = drifted.to_dict(orient="records")
    sent = 0
    for start in range(0, len(records), 100):
        batch = records[start : start + 100]
        response = client.post(f"{api}/predict", headers=headers, json={"records": batch})
        response.raise_for_status()
        sent += len(response.json()["predictions"])
    print(f"{sent} predictions recorded (avg latency {response.json()['latency_ms']} ms)")

    step("Run drift detection")
    response = client.post(f"{api}/monitoring/drift/run", headers=headers, json={"window_size": 600})
    response.raise_for_status()
    report = response.json()
    print(f"drift share {report['drift_share']:.2%} over {report['feature_count']} features -> {report['severity']}")

    step("Evaluate incidents")
    response = client.post(f"{api}/incidents/evaluate", headers=headers)
    print("operational incidents created:", response.json()["created"])
    incidents = client.get(f"{api}/incidents", headers=headers).json()
    for incident in incidents[:3]:
        print(f"  [{incident['severity'].upper()}] {incident['title']}")

    step("Upload newly labelled production data")
    new_labels_path = SAMPLE / "customer_churn_new_labels.csv"
    if new_labels_path.exists():
        with new_labels_path.open("rb") as handle:
            response = client.post(
                f"{api}/datasets/upload",
                headers=headers,
                files={"file": (new_labels_path.name, handle, "text/csv")},
                data={"name": "Churn — new labelled production data"},
            )
        response.raise_for_status()
        retrain_dataset_id = response.json()["id"]
        print(f"labelled dataset #{retrain_dataset_id}: {response.json()['n_rows']} rows")
    else:
        retrain_dataset_id = None

    step("Recommend + run retraining")
    model_id = results["model_id"]
    incident_id = incidents[0]["id"] if incidents else None
    response = client.post(
        f"{api}/retraining/recommend",
        headers=headers,
        json={"model_id": model_id, "incident_id": incident_id, "reason": "Drift detected on production traffic"},
    )
    response.raise_for_status()
    retraining_id = response.json()["id"]
    response = client.post(
        f"{api}/retraining/start",
        headers=headers,
        json={
            "retraining_id": retraining_id,
            "dataset_id": retrain_dataset_id,
            "tune": True,
            "optuna_trials": 5,
        },
    )
    response.raise_for_status()
    run = {}
    for _ in range(180):
        run = client.get(f"{api}/retraining/{retraining_id}", headers=headers).json()
        print(f"  status: {run['status']}")
        if run["status"] not in {"recommended", "queued", "running"}:
            break
        time.sleep(2)
    print(f"retraining #{retraining_id} status: {run['status']}")
    comparison = run.get("comparison") or {}
    if "primary_gain" in comparison:
        print("  primary gain:", comparison["primary_gain"])
        print("  champion:", {k: round(v, 4) for k, v in comparison["champion"].items() if isinstance(v, (int, float))})
        print("  challenger:", {k: round(v, 4) for k, v in comparison["challenger"].items() if isinstance(v, (int, float))})
    print("  passed acceptance:", run.get("passed_acceptance"))
    if run.get("error_message"):
        print("  error:", run["error_message"])

    step("Human approval")
    response = client.post(
        f"{api}/retraining/{retraining_id}/decision",
        headers=headers,
        json={"approve": True, "notes": "Approved after reviewing the challenger comparison"},
    )
    if response.status_code == 409:
        print("challenger did not pass acceptance — production model kept as is")
    else:
        response.raise_for_status()
        print("approved ->", response.json()["status"])

    step("Final state")
    overview = client.get(f"{api}/monitoring/overview", headers=headers).json()
    print(json.dumps(overview["totals"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
