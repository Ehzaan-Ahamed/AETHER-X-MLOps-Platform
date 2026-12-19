# AETHER-X — Database design

PostgreSQL in production, SQLite for tests and zero-setup demos. The same SQLAlchemy models drive both.

## 1. ER diagram

```mermaid
erDiagram
    users ||--o{ datasets : owns
    users ||--o{ experiments : runs
    users ||--o{ models : registers
    users ||--o{ deployments : activates
    users ||--o{ retraining_history : requests
    users ||--o{ approval_logs : acts

    datasets ||--o{ experiments : "is trained on"
    datasets ||--o{ models : "originates"
    datasets ||--o{ retraining_history : "retraining data"

    experiments ||--o{ model_versions : produces
    models ||--o{ model_versions : "has versions"
    model_versions ||--o{ deployments : "is deployed as"
    model_versions ||--o{ predictions : "serves"
    model_versions ||--o{ drift_reports : "is analysed in"
    model_versions ||--o{ retraining_history : "base / challenger"

    deployments ||--o{ predictions : records
    deployments ||--o{ monitoring_logs : aggregates
    deployments ||--o{ drift_reports : "is checked by"
    deployments ||--o{ incidents : raises

    drift_reports ||--o{ incidents : triggers
    incidents ||--o{ retraining_history : motivates
```

## 2. Tables

### users
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| email | varchar(255) | unique, indexed |
| full_name | varchar(255) | |
| hashed_password | varchar(255) | pbkdf2-sha256 |
| role | varchar(32) | `admin` / `ml_engineer` / `viewer` |
| is_active | bool | |
| created_at | datetime | UTC |

### datasets
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| name | varchar(255) | |
| original_filename | varchar(255) | |
| file_path | varchar(1024) | path in the artifact store |
| file_size_bytes | int | |
| n_rows, n_columns | int | |
| task_type | varchar(32) nullable | `classification` / `regression` |
| target_column | varchar(255) nullable | |
| analysis | JSON | full profile: quality, distributions, correlation, recommendations |
| owner_id | FK users.id (SET NULL) | |
| created_at | datetime | indexed |

### experiments
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| name | varchar(255) | |
| dataset_id | FK datasets.id (CASCADE) | indexed |
| task_type, target_column | varchar | |
| primary_metric | varchar(32) | accuracy / f1 / rmse / … |
| algorithms | JSON | list of algorithm ids |
| status | varchar(32) | `pending` → `running` → `completed` / `failed` |
| progress | int | 0–100 |
| stage_message | varchar(255) | what the worker is doing |
| results | JSON | candidates, ranking, winner, features, split sizes |
| error_message | text | traceback message on failure |
| tune | bool | Optuna enabled |
| created_by | FK users.id | |
| started_at, finished_at, created_at | datetime | |

### models
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| name | varchar(255) | indexed; versions group under one name |
| task_type, target_column | varchar | |
| dataset_id | FK datasets.id (SET NULL) | |
| description | text | |
| created_by | FK users.id | |
| created_at | datetime | |

### model_versions
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| model_id | FK models.id (CASCADE) | indexed |
| experiment_id | FK experiments.id (SET NULL) | |
| version | int | unique per model (`uq_model_version`) |
| algorithm | varchar(64) | |
| params, metrics | JSON | hyper-parameters, evaluation metrics |
| feature_names | JSON | columns used by the pipeline |
| schema_info | JSON | numeric ranges, category values, target classes |
| artifact_path | varchar(1024) | `model.joblib` |
| reference_data_path | varchar(1024) | `reference_data.csv` for drift |
| mlflow_run_id | varchar(64) nullable | null when MLflow is disabled |
| role | varchar(16) | `champion` / `challenger` / `archived` |
| is_current | bool | |
| created_at | datetime | indexed |

### deployments
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| model_version_id | FK model_versions.id (CASCADE) | indexed |
| environment | varchar(32) | default `production` |
| status | varchar(32) | `active` / `rolled_back`, indexed |
| notes | text | |
| activated_by | FK users.id | |
| activated_at, deactivated_at | datetime | indexed |

### predictions
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| deployment_id | FK deployments.id (CASCADE) | |
| model_version_id | FK model_versions.id | |
| request_payload | JSON | the feature record — also the drift input |
| prediction | JSON | value, confidence, per-class probabilities |
| predicted_label / predicted_value | varchar / float | |
| confidence | float | max class probability |
| latency_ms | float | |
| status | varchar(16) | `success` / `error` |
| error_message | text | |
| actual_label / actual_value | varchar / float | ground truth from feedback |
| labelled_at | datetime | |
| created_at | datetime | indexed; composite index `(deployment_id, created_at)` |

### monitoring_logs
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| deployment_id | FK deployments.id (CASCADE) | indexed |
| window_start, window_end | datetime | |
| total_predictions, error_count | int | |
| error_rate, avg_latency_ms, p95_latency_ms | float | |
| prediction_distribution | JSON | class counts or value histogram |
| performance | JSON | labelled metrics for the window |
| created_at | datetime | indexed |

### drift_reports
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| deployment_id | FK deployments.id (CASCADE) | indexed |
| model_version_id | FK model_versions.id | |
| method | varchar(64) | `ks_2samp + chi2 + PSI` |
| sample_size, reference_size | int | |
| feature_count, drifted_feature_count | int | |
| drift_share | float | drifted / total |
| dataset_drift | bool | indexed |
| severity | varchar(16) | `none` / `info` / `warning` / `critical` |
| details | JSON | per-feature statistics + thresholds |
| created_at | datetime | indexed |

### incidents
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| deployment_id | FK deployments.id (SET NULL) | indexed |
| drift_report_id | FK drift_reports.id (SET NULL) | |
| title, category | varchar | `data_drift` / `latency` / `errors` / `prediction_anomaly` / `performance` |
| severity | varchar(16) | indexed |
| status | varchar(16) | `open` / `investigating` / `resolved`, indexed |
| summary, recommendation | text | |
| evidence | JSON | the exact numbers that triggered it |
| detected_by | varchar(64) | `rules` / `thresholds` / `isolation_forest` / `rules+statistics` |
| created_at, resolved_at | datetime | |

### retraining_history
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| model_id | FK models.id (CASCADE) | indexed |
| base_version_id / challenger_version_id | FK model_versions.id | |
| incident_id | FK incidents.id (SET NULL) | |
| dataset_id | FK datasets.id (SET NULL) | |
| trigger | varchar(64) | `incident` / `manual` |
| status | varchar(32) | `recommended` → `queued` → `running` → `pending_approval` → `deployed` / `rejected` / `failed` |
| comparison | JSON | champion vs challenger metrics, deltas, primary gain |
| acceptance | JSON | criteria and per-check pass/fail |
| passed_acceptance | bool | |
| requested_by / decided_by | FK users.id | |
| decision_notes | text | |
| created_at, decided_at | datetime | |

### approval_logs
| Column | Type | Notes |
|---|---|---|
| id | int PK | |
| entity_type | varchar(64) | `deployment` / `retraining` |
| entity_id | int | |
| action | varchar(64) | `activate` / `rollback` / `approve` / `reject` |
| actor_id | FK users.id | |
| actor_email | varchar(255) | denormalised so the log survives user deletion |
| notes | text | |
| created_at | datetime | indexed |

## 3. Indexing strategy

* Foreign keys used in filters are indexed (`datasets.owner_id`, `experiments.dataset_id`,
  `model_versions.model_id`, `deployments.model_version_id`, `drift_reports.deployment_id`,
  `incidents.status`, `retraining_history.status`).
* `predictions` carries a composite index `(deployment_id, created_at)` — the monitoring queries always
  filter by deployment and order by time.
* Time-series tables (`predictions`, `monitoring_logs`, `drift_reports`, `incidents`) index `created_at`
  for the dashboard's "recent" queries.

## 4. Migrations

```powershell
cd backend
alembic upgrade head                                   # apply
alembic revision --autogenerate -m "add column x"      # after model changes
```

`0001_initial_schema` materialises the full ORM metadata, which keeps the baseline in sync with
`app/models`. Subsequent revisions should be autogenerated from the models.

## 5. Storage split

| Data | Where | Why |
|---|---|---|
| Model pipeline | `backend/artifacts/models/model_{id}/v{version}/model.joblib` | binary, large, loaded by the prediction path |
| Reference sample | `.../reference_data.csv` | drift baseline, human-readable, diffable |
| Input schema + target classes | `.../schema.json` | validation and label decoding |
| Run metadata | `.../metadata.json` | a self-contained record next to the artifact |
| Everything else | PostgreSQL | queryable, joinable, transactional |

Only paths are stored in the database, so a backup is "database dump + artifact directory".
