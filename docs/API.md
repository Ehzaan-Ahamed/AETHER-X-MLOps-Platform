# AETHER-X — API reference

Base URL `http://localhost:8000/api` · Interactive docs at `/docs` (Swagger) and `/redoc`.
All endpoints except `/auth/register`, `/auth/login` and `/system/health` require
`Authorization: Bearer <token>`.

Role levels: **viewer** < **ml_engineer** < **admin**. A required role is the *minimum*.

---

## Authentication

### POST /api/auth/register
```json
{ "email": "you@company.com", "password": "StrongPass123", "full_name": "Your Name", "role": "ml_engineer" }
```
→ `201` `{ "access_token": "...", "token_type": "bearer", "expires_in_minutes": 720, "user": { ... } }`

The first account created in an empty database becomes `admin`. Afterwards, self-registration is limited
to `ml_engineer` and `viewer` — asking for `admin` returns `422`.

### POST /api/auth/login
```json
{ "email": "admin@aetherx.ai", "password": "Admin@12345" }
```
→ `200` same shape · `401` on bad credentials.

### GET /api/auth/me → current user
### POST /api/auth/logout → instructs the client to discard the token
### GET /api/auth/users → all users *(admin)*

---

## Datasets

### POST /api/datasets/upload *(ml_engineer)*
`multipart/form-data`: `file` (`.csv`, `.xlsx`, `.xls`), optional `name`.
→ `201` dataset with the full `analysis` object. `400` bad type/parse, `413` over `MAX_UPLOAD_MB`.

The analysis contains: `n_rows`, `n_columns`, `numeric_columns`, `categorical_columns`,
`missing_by_column`, `missing_pct_by_column`, `duplicate_rows`, `outliers`, `distributions`,
`top_categories`, `correlation`, `columns`, `quality {score, grade}`, `recommendations`, `target`, `preview`.

### GET /api/datasets?limit=100
### GET /api/datasets/{id}
### GET /api/datasets/{id}/analysis
### GET /api/datasets/{id}/preview?limit=25
### PATCH /api/datasets/{id} *(ml_engineer)* — `{ "name", "task_type", "target_column" }`
### POST /api/datasets/{id}/reanalyze?target_column=churn *(ml_engineer)*
### DELETE /api/datasets/{id} *(admin)* → `204`

---

## Training

### GET /api/training/options
Algorithms and metrics actually available in this installation:
```json
{
  "classification": { "algorithms": [{"id": "logistic_regression", "label": "Logistic Regression"}],
                      "metrics": ["accuracy","precision","recall","f1","roc_auc"], "default_metric": "f1" },
  "regression":     { "algorithms": [ ... ], "metrics": ["mae","mse","rmse","r2"], "default_metric": "rmse" }
}
```

### POST /api/training/start *(ml_engineer)* → `202`
```json
{
  "dataset_id": 1, "task_type": "classification", "target_column": "churn",
  "algorithms": ["logistic_regression", "random_forest"], "primary_metric": "f1",
  "tune": true, "optuna_trials": 5, "model_name": "Customer Churn"
}
```
Returns the experiment immediately; training runs in the background.

### GET /api/training/{id}/status
```json
{ "id": 1, "status": "running", "progress": 47, "stage_message": "Training Random Forest",
  "results": null, "error_message": null }
```

### GET /api/training/{id}/results
```json
{ "experiment": { ... }, "results": {
    "primary_metric": "f1", "train_rows": 960, "test_rows": 240, "feature_count": 8,
    "candidates": [ { "algorithm": "logistic_regression", "metrics": {"f1": 0.5654, "...": 0},
                      "params": {"C": 1.2}, "tuned": true, "train_seconds": 3.4 } ],
    "ranking": ["logistic_regression", "random_forest", "decision_tree"],
    "best": { "algorithm": "logistic_regression", "label": "Logistic Regression",
              "metrics": { ... }, "primary_value": 0.5654 },
    "model_id": 1, "model_version_id": 1, "version": 1 } }
```

### GET /api/training?limit=50

---

## Model registry

| Method | Path | Returns |
|---|---|---|
| GET | `/api/models` | registered models |
| GET | `/api/models/{id}` | model + versions |
| GET | `/api/models/{id}/versions` | versions, newest first |
| GET | `/api/models/versions/{version_id}` | one version incl. artifact paths |
| POST | `/api/models/compare` | `{ "version_ids": [1, 2] }` → side-by-side metrics |

---

## Deployments

### POST /api/deployments *(admin)* → `201`
```json
{ "model_version_id": 1, "environment": "production", "notes": "initial rollout" }
```
The artifact must load, otherwise `409`. Activating deactivates the previous deployment of the same model
and promotes the version to `champion`.

### GET /api/deployments
### GET /api/deployments/status → `{ "active": true, "model_name": "Customer Churn", "version": 2, ... }`
### POST /api/deployments/{id}/activate *(admin)*
### POST /api/deployments/{id}/approve *(admin)* — approval gate, same effect as activation
### POST /api/deployments/{id}/rollback *(admin)* — restores the previous deployment; `409` if none exists

---

## Predictions

### POST /api/predict *(ml_engineer)*
```json
{ "records": [ { "tenure_months": 12, "monthly_spend": 88.5, "contract_type": "monthly" } ],
  "deployment_id": null, "model_version_id": null }
```
→ `200`
```json
{ "deployment_id": 1, "model_version_id": 1, "model_name": "Customer Churn", "version": 1,
  "algorithm": "logistic_regression", "task_type": "classification", "latency_ms": 3.02,
  "predictions": [ { "prediction": "0", "confidence": 0.87,
                     "probabilities": { "0": 0.87, "1": 0.13 } } ] }
```
Unknown keys are ignored; missing features are imputed by the pipeline. `409` when nothing is deployed,
`413` above `MAX_PREDICTION_BATCH`, `422` when no known feature is supplied.

### POST /api/predict/feedback *(ml_engineer)*
```json
{ "items": [ { "prediction_id": 12, "actual": 1 } ] }
```
Attaches ground truth, which is what unlocks live performance metrics.

---

## Monitoring

| Method | Path | Returns |
|---|---|---|
| GET | `/api/monitoring/overview` | totals, drift summary, latency, errors, live performance, recent predictions, recent experiments, attention list |
| GET | `/api/monitoring/metrics?hours=24&deployment_id=1` | hourly buckets: volume, errors, avg latency, p95 |
| GET | `/api/monitoring/windows?limit=50` | aggregated `monitoring_logs` |
| GET | `/api/monitoring/drift?limit=50` | drift report history |
| POST | `/api/monitoring/drift/run` *(ml_engineer)* | `{ "window_size": 500 }` → new drift report; also writes a monitoring window and opens an incident when needed |

---

## Incidents

| Method | Path | Notes |
|---|---|---|
| GET | `/api/incidents?status=open&limit=100` | filter by status |
| GET | `/api/incidents/{id}` | full evidence |
| PATCH | `/api/incidents/{id}` *(ml_engineer)* | `{ "status": "investigating", "notes": "..." }` |
| POST | `/api/incidents/evaluate` *(ml_engineer)* | threshold + Isolation Forest sweep over stored windows |
| GET | `/api/incidents/{id}/narrative` | LLM phrasing when configured, else the deterministic summary (`source` says which) |

---

## Retraining

| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/api/retraining/recommend` | ml_engineer | `{ "model_id": 1, "incident_id": 3, "dataset_id": 2, "reason": "..." }` → `201` |
| POST | `/api/retraining/start` | ml_engineer | `{ "retraining_id": 1, "dataset_id": 2, "tune": true, "optuna_trials": 5 }` → `202` |
| GET | `/api/retraining/history?model_id=1` | any | |
| GET | `/api/retraining/{id}` | any | status, comparison, acceptance |
| POST | `/api/retraining/{id}/decision` | **admin** | `{ "approve": true, "notes": "reviewed" }` |

Statuses: `recommended` → `queued` → `running` → `pending_approval` → `deployed` / `rejected`, or
`completed` (acceptance failed) / `failed`. Approving a run that did not pass acceptance returns `409`.

---

## Reports

| Method | Path | Notes |
|---|---|---|
| GET | `/api/reports` | catalogue of nine reports |
| GET | `/api/reports/{id}` | JSON preview, up to 50 rows |
| GET | `/api/reports/{id}/export?format=csv` | CSV download |
| GET | `/api/reports/{id}/export?format=pdf` | PDF download (reportlab) |

Report ids: `platform_overview`, `dataset_analysis`, `training_results`, `model_registry`,
`deployment_history`, `drift_reports`, `monitoring_history`, `incidents`, `retraining_history`.

---

## System

| Method | Path | Notes |
|---|---|---|
| GET | `/api/system/health` | database connectivity + installed capabilities |
| GET | `/api/system/settings` | non-secret runtime configuration |
| GET | `/api/system/metrics` | Prometheus exposition format |

```json
// GET /api/system/health
{ "status": "ok", "app": "AETHER-X", "version": "1.0.0", "environment": "development",
  "database": { "connected": true, "dialect": "postgresql" },
  "capabilities": { "xgboost": true, "optuna": true, "mlflow": true, "evidently": false,
                    "prometheus": true, "llm_narrative": false },
  "tracking_backend": "mlflow" }
```

---

## Error format

Every error returns `{ "detail": "human readable message" }` with a proper status code:

| Code | Meaning |
|---|---|
| 400 | invalid request (bad file type, unknown column, invalid metric) |
| 401 | missing, expired or invalid token |
| 403 | role too low |
| 404 | resource not found |
| 409 | state conflict (nothing deployed, artifact missing, run already started) |
| 413 | payload too large (upload or prediction batch) |
| 422 | schema validation failure (Pydantic) |
