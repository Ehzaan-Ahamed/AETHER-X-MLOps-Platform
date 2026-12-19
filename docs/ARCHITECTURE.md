# AETHER-X — Architecture

## 1. Layered view

```mermaid
flowchart TB
    subgraph Client["Browser — React 18 + Vite"]
        UI["17 pages · Tailwind · Recharts"]
        APIC["api/client.js — JWT fetch wrapper"]
        UI --> APIC
    end

    subgraph API["FastAPI application"]
        ROUTES["11 routers<br/>auth · datasets · training · models · deployments<br/>predict · monitoring · incidents · retraining · reports · system"]
        DEPS["Dependencies<br/>JWT auth · role guard · DB session"]
        ROUTES --> DEPS
    end

    subgraph SERVICES["Service layer"]
        DS["dataset_service"]
        TR["training_service"]
        REG["registry_service"]
        DEP["deployment_service"]
        MON["monitoring_service"]
        INC["incident_service"]
        RET["retraining_service"]
        REP["report_service"]
    end

    subgraph ENGINES["Compute engines"]
        ML["ml_engine<br/>preprocessing · algorithms<br/>metrics · trainer"]
        DRIFT["drift_detection<br/>KS · chi² · PSI"]
        PERF["monitoring<br/>latency · errors · labels"]
    end

    subgraph STORAGE["Persistence"]
        DB[("PostgreSQL / SQLite<br/>12 tables")]
        ART[["Artifact store<br/>model.joblib · reference_data.csv · schema.json"]]
        MLF[["MLflow tracking<br/>(optional)"]]
    end

    APIC -->|"HTTPS / JSON"| ROUTES
    ROUTES --> SERVICES
    DS --> ML
    TR --> ML
    TR --> REG
    DEP --> ART
    REG --> ART
    REG --> MLF
    MON --> DRIFT
    MON --> PERF
    INC --> MON
    RET --> TR
    SERVICES --> DB
```

## 2. Why these boundaries

| Boundary | Reason |
|---|---|
| Routers ↔ services | Routers only validate input, enforce roles and shape responses. All decisions live in services, so they can be unit-tested and reused (the retraining engine reuses the training service). |
| Services ↔ engines | The ML engine knows nothing about HTTP or the database; it takes a DataFrame and returns results. That is what makes `run_training()` reusable for the demo script and the retraining worker. |
| Compute ↔ storage | Large artifacts (model bundles, reference samples) live on disk; only paths are stored in PostgreSQL. The database stays small and fast. |
| Optional integrations | MLflow, Evidently, XGBoost, Prometheus are imported behind `try/except` and reported by `/api/system/health`. Missing one never breaks the platform. |

## 3. The end-to-end request flow

```mermaid
sequenceDiagram
    autonumber
    actor U as ML Engineer
    participant F as React UI
    participant A as FastAPI
    participant S as Service layer
    participant M as ML engine
    participant D as Database
    participant K as Artifact store

    U->>F: upload dataset.csv
    F->>A: POST /api/datasets/upload
    A->>S: dataset_service.save_upload()
    S->>S: validate extension, size, parse
    S->>S: analyze_dataframe() → quality, drift-ready profile
    S->>D: INSERT datasets
    A-->>F: dataset + analysis

    U->>F: choose task, target, algorithms
    F->>A: POST /api/training/start
    A->>S: create_experiment() → INSERT experiments (pending)
    A-->>F: 202 + experiment id
    A->>S: background: run_experiment()

    S->>M: run_training(df, task, target)
    M->>M: prune identifiers → split → Pipeline per algorithm
    M->>M: Optuna tuning (CV on train only)
    M->>M: evaluate on held-out test set
    M-->>S: candidates + winner
    S->>K: save model.joblib + reference_data.csv + schema.json
    S->>D: INSERT models, model_versions

    F->>A: GET /api/training/{id}/status (poll)
    A-->>F: progress %, stage, then completed

    U->>F: deploy version
    F->>A: POST /api/deployments
    A->>S: deployment_service.activate()
    S->>K: load artifact (must succeed before "deployed")
    S->>D: INSERT deployments, UPDATE roles → champion

    U->>F: send prediction
    F->>A: POST /api/predict
    A->>S: predict(records)
    S->>K: cached pipeline
    S->>D: INSERT predictions (payload, latency, status)

    U->>F: run drift detection
    F->>A: POST /api/monitoring/drift/run
    A->>S: monitoring_service.run_drift()
    S->>D: SELECT recent predictions
    S->>S: detect_drift(reference vs production)
    S->>D: INSERT drift_reports, monitoring_logs
    S->>D: INSERT incidents (if drift or threshold breach)

    U->>F: request retraining
    F->>A: POST /api/retraining/recommend + /start
    A->>S: run_retraining_job() in background
    S->>M: train challenger on original + new labelled rows
    S->>S: compare_versions() + acceptance checks
    S->>D: UPDATE retraining_history → pending_approval

    U->>F: approve (admin only)
    F->>A: POST /api/retraining/{id}/decision
    A->>S: retraining_service.decide()
    S->>S: deployment_service.activate(challenger)
    S->>D: INSERT approval_logs, UPDATE retraining_history → deployed
```

## 4. Data model at a glance

Twelve tables in five clusters (full detail in [DATABASE.md](DATABASE.md)):

```
users
  └─ datasets ── experiments ── model_versions ── deployments ── predictions
                                    │                 │
                                    │                 ├─ monitoring_logs
                                    │                 ├─ drift_reports ── incidents
                                    └─ models ────────┴─ retraining_history ── approval_logs
```

## 5. The ML engine in detail

```mermaid
flowchart LR
    A["DataFrame"] --> B["prune_features()<br/>drop constant · unique-ID · high-cardinality"]
    B --> C["train/test split<br/>stratified for classification"]
    C --> D["ColumnTransformer<br/>median/mode impute · StandardScaler<br/>OneHotEncoder(handle_unknown)"]
    D --> E["Pipeline per algorithm"]
    E --> F["Optuna tuning<br/>3-fold CV on TRAIN ONLY"]
    F --> G["Fit on full train split"]
    G --> H["Evaluate on TEST split"]
    H --> I["Rank by primary metric<br/>lower-is-better for MAE/MSE/RMSE"]
    I --> J["Winner → artifact bundle"]
```

* **Leakage control** — the preprocessor is a pipeline step, so it is fitted inside every cross-validation
  fold and on the final training split only.
* **Metric direction** — `is_better()` knows MAE/MSE/RMSE are minimised; everything else is maximised.
  Regression never reports accuracy.
* **Version safety** — `_compatible()` filters hyper-parameters against the installed Scikit-learn
  signature, so a renamed parameter (for example `penalty` → removed, `C` → `alpha` in newer releases)
  cannot crash tuning.
* **Artifact bundle** — `model.joblib` (pipeline), `reference_data.csv` (up to 2,000 training rows for
  drift), `schema.json` (input schema + target classes), `metadata.json` (algorithm, metrics, params).

## 6. Drift engine

| Feature type | Test | Drift rule |
|---|---|---|
| Numeric | Two-sample Kolmogorov–Smirnov (`scipy.stats.ks_2samp`) | p < 0.05 **or** PSI > 0.2 |
| Categorical | Chi-square contingency on value counts | p < 0.05 **or** PSI > 0.2 |
| Dataset | Share of drifting features | ≥ 30% → drift, ≥ 50% → critical |

PSI is computed on the reference histogram edges (numeric) or the union of categories (categorical).
Evidently AI, when installed, runs as an additional cross-check and its output is stored under
`details.evidently`; the verdict always comes from the deterministic engine so results are reproducible.

## 7. Retraining and approval

```mermaid
stateDiagram-v2
    [*] --> recommended: incident or manual review
    recommended --> queued: POST /retraining/start
    queued --> running: background worker
    running --> pending_approval: acceptance passed
    running --> completed: acceptance failed
    running --> failed: error
    pending_approval --> deployed: admin approves
    pending_approval --> rejected: admin rejects
    completed --> [*]
    deployed --> [*]
```

**Acceptance criteria** (all configurable through `.env`):

1. primary metric must improve by at least `RETRAIN_MIN_IMPROVEMENT` (default 0.01);
2. guardrail metrics (precision, recall, f1, r2) may not drop by more than
   `RETRAIN_GUARDRAIL_TOLERANCE` (default 0.05);
3. a human administrator must approve — no endpoint deploys a challenger on its own.

The champion stays in production until step 3 completes. On approval the challenger becomes champion, the
previous version is archived, and the old deployment row remains available for rollback.

## 8. Background work

Long-running jobs (training, retraining) are dispatched with FastAPI `BackgroundTasks` and run in the
worker thread pool, each with its own database session so they never share a request transaction.
Status is persisted in `experiments.status/progress/stage_message`, which the UI polls every 1.5 s.

**Known limitation:** this is in-process execution. For multi-worker or multi-host deployments, swap the
dispatcher for Celery/RQ with Redis — the service functions already take explicit IDs and open their own
sessions, so only the dispatch line changes.

## 9. Security model

| Concern | Implementation |
|---|---|
| Password storage | `passlib` pbkdf2-sha256, never plaintext |
| Session | Signed JWT (HS256), 12 h default, `SECRET_KEY` from environment |
| Roles | `viewer` < `ml_engineer` < `admin`; enforced by a `require_role()` dependency |
| Self-registration | Can only create `ml_engineer` / `viewer`; admin is granted by the first-user rule or by an admin |
| Uploads | Extension allow-list, 50 MB cap enforced while streaming, content parsed before acceptance |
| Artifacts | Loaded by path from the artifact directory only; a missing artifact blocks deployment with 409 |
| Secrets | `.env` only, `.gitignore`d, `.env.example` carries placeholders |
| Audit | Every activation, rollback, approval and rejection writes to `approval_logs` |

## 10. Performance notes

* Model pipelines are cached in-process per version (`deployment_service._CACHE`), so a prediction costs
  one `predict()` call — measured ~3 ms for a 100-row batch on the bundled dataset.
* Predictions are written in a single commit per request, not per record.
* Reference data is capped at 2,000 rows, which keeps drift detection under a second while remaining
  statistically sufficient.
* Training subsamples to 80,000 rows on very large files and says so in the results.
