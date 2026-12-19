from __future__ import annotations


def test_report_catalogue(client, admin_headers):
    reports = client.get("/api/reports", headers=admin_headers).json()
    ids = {r["id"] for r in reports}
    assert {"platform_overview", "drift_reports", "retraining_history", "model_registry"} <= ids


def test_csv_export(client, admin_headers, deployed_model):
    response = client.get("/api/reports/model_registry/export?format=csv", headers=admin_headers)
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers["content-disposition"]
    body = response.text
    assert "model" in body.lower()
    assert len(body.splitlines()) >= 2


def test_pdf_export(client, admin_headers, deployed_model):
    response = client.get("/api/reports/platform_overview/export?format=pdf", headers=admin_headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_report_preview(client, admin_headers, deployed_model):
    response = client.get("/api/reports/dataset_analysis", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["row_count"] >= 1
    assert body["sections"][0]["rows"]


def test_unknown_report_returns_404(client, admin_headers):
    assert client.get("/api/reports/nope", headers=admin_headers).status_code == 404
    assert client.get("/api/reports/nope/export?format=csv", headers=admin_headers).status_code == 404


def test_invalid_export_format_rejected(client, admin_headers):
    assert client.get("/api/reports/platform_overview/export?format=xlsx", headers=admin_headers).status_code == 422
