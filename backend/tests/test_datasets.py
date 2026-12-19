from __future__ import annotations

from tests.conftest import churn_frame, csv_bytes


def test_upload_and_profile_dataset(client, admin_headers):
    frame = churn_frame(n=200)
    response = client.post(
        "/api/datasets/upload",
        headers=admin_headers,
        files={"file": ("profile.csv", csv_bytes(frame), "text/csv")},
        data={"name": "Profile Dataset"},
    )
    assert response.status_code == 201, response.text
    dataset = response.json()

    assert dataset["n_rows"] == 200
    assert dataset["n_columns"] == frame.shape[1]

    analysis = dataset["analysis"]
    for key in ("quality", "columns", "missing_by_column", "distributions", "correlation", "recommendations"):
        assert key in analysis
    assert 0 <= analysis["quality"]["score"] <= 100
    assert "contract_type" in analysis["categorical_columns"]
    assert "monthly_spend" in analysis["numeric_columns"]


def test_analysis_and_preview_endpoints(client, admin_headers, uploaded_dataset):
    dataset_id = uploaded_dataset["id"]

    analysis = client.get(f"/api/datasets/{dataset_id}/analysis", headers=admin_headers)
    assert analysis.status_code == 200
    assert analysis.json()["n_rows"] > 0

    preview = client.get(f"/api/datasets/{dataset_id}/preview?limit=5", headers=admin_headers)
    assert preview.status_code == 200
    body = preview.json()
    assert len(body["rows"]) == 5
    assert "churn" in body["columns"]


def test_rejects_unsupported_file_type(client, admin_headers):
    response = client.post(
        "/api/datasets/upload",
        headers=admin_headers,
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_rejects_empty_file(client, admin_headers):
    response = client.post(
        "/api/datasets/upload",
        headers=admin_headers,
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert response.status_code == 400


def test_missing_dataset_returns_404(client, admin_headers):
    assert client.get("/api/datasets/99999", headers=admin_headers).status_code == 404


def test_set_target_and_task_type(client, admin_headers):
    frame = churn_frame(n=120)
    created = client.post(
        "/api/datasets/upload",
        headers=admin_headers,
        files={"file": ("config.csv", csv_bytes(frame), "text/csv")},
    ).json()
    response = client.patch(
        f"/api/datasets/{created['id']}",
        headers=admin_headers,
        json={"task_type": "classification", "target_column": "churn"},
    )
    assert response.status_code == 200
    assert response.json()["target_column"] == "churn"
    assert response.json()["task_type"] == "classification"

    bad = client.patch(
        f"/api/datasets/{created['id']}", headers=admin_headers, json={"target_column": "does_not_exist"}
    )
    assert bad.status_code == 400
