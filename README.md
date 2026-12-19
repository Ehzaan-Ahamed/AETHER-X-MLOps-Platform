# AETHER-X

**An intelligent MLOps framework for continuous model monitoring, drift detection and adaptive retraining.**

AETHER-X is a working, end-to-end MLOps platform — not a mock-up. You upload a dataset, it profiles it,
trains and tunes several algorithms, registers the winner as a model version, deploys it behind a real
prediction API, monitors live traffic, detects statistical drift, opens incidents, trains a challenger and
deploys it **only after a human approves**.

```
dataset → profile → train → compare → register → deploy → predict
        → monitor → drift → incident → retrain → compare → approve → rollback-ready
```

---

## 1. What actually runs

| Module | What it does | Where |
|---|---|---|
| 1. Authentication | JWT login, pbkdf2-sha256 password hashing, roles (admin / ml_engineer / viewer), protected routes | `backend/app/api/auth.py` |
| 2. Dataset intelligence | CSV/Excel upload with validation, profiling, quality score, missing values, outliers, correlation, recommendations | `backend/app/services/dataset_service.py`, `backend/app/ml_engine/preprocessing.py` |
| 3. Automated ML | 4–5 algorithms, leakage-safe pipelines, Optuna tuning, held-out evaluation, automatic winner selection | `backend/app/ml_engine/trainer.py` |
| 4. Model registry | Versioned model artifacts, champion / challenger roles, metric history, optional MLflow tracking | `backend/app/services/registry_service.py` |
| 5. Deployment | Real prediction API, artifact loading with a warm cache, prediction logging, activate / rollback | `backend/app/services/deployment_service.py` |
| 6. Monitoring | Prediction volume, latency percentiles, error rate, live metrics from labelled feedback | `backend/app/services/monitoring_service.py` |
| 7. Drift detection | KS test (numeric), chi-square (categorical), PSI effect size, dataset-level drift share and severity | `backend/app/drift_detection/detector.py` |
| 8. Incidents | Automatic incidents from drift, latency/error thresholds and Isolation Forest anomalies | `backend/app/services/incident_service.py` |
| 9. Retraining | Recommendation → challenger training → acceptance criteria → human approval → deployment | `backend/app/services/retraining_service.py` |
| 10. Reports | Nine reports, each generated from live database rows, exportable as CSV or PDF | `backend/app/services/report_service.py` |

Every number on the dashboard comes from a database query. If the database is empty, the UI shows empty
states — never fake statistics.

---

## 2. Technology

**Backend** — Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PyJWT, passlib
**ML** — Scikit-learn, XGBoost (optional), Optuna, Pandas, NumPy, SciPy
**MLOps** — MLflow (optional), Evidently (optional), Prometheus, Docker
**Database** — PostgreSQL (SQLite for zero-setup demos and tests)
**Frontend** — React 18, Vite, Tailwind CSS, Recharts

Optional libraries are detected at runtime (`GET /api/system/health` shows what is installed). The
platform never breaks because one of them is missing — it falls back to its built-in implementation.

---

## 3. Quick start

### 3.1 Backend

```powershell
cd aether-x\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item ..\.env.example ..\.env        # edit DATABASE_URL if you use PostgreSQL
uvicorn app.main:app --reload --port 8000
```

Open <http://localhost:8000/docs> for Swagger.

No PostgreSQL yet? Use SQLite — everything works:

```powershell
$env:DATABASE_URL="sqlite:///./aether.db"
uvicorn app.main:app --reload --port 8000
```

The first start creates the schema and a bootstrap administrator:

```
admin@aetherx.ai / Admin@12345
```

### 3.2 Frontend

```powershell
cd aether-x\frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to port 8000.

### 3.3 Full demo in one command

With the backend running:

```powershell
cd aether-x\backend
python scripts/generate_sample_data.py     # creates sample_data\*.csv
python scripts/seed_demo.py                # drives the whole workflow over HTTP
```

`seed_demo.py` uploads the churn dataset, trains and tunes four algorithms, deploys the winner, sends 600
drifting predictions, runs drift detection, opens an incident, retrains on newly labelled data, and
approves the challenger — printing the champion-vs-challenger comparison as it goes.

### 3.4 Tests

```powershell
cd aether-x\backend
pytest
```

47 tests cover authentication, dataset validation, classification and regression training, model
registration, prediction APIs, drift detection, incidents, retraining, approval, rollback and the complete
dataset-to-deployment workflow.

### 3.5 Docker

```powershell
docker compose up --build
```

Frontend on <http://localhost:8080>, API on <http://localhost:8000>, PostgreSQL on 5432.

---

## 4. Repository layout

```
aether-x/
├── backend/
│   ├── app/
│   │   ├── api/              # 11 routers: auth, datasets, training, models, deployments,
│   │   │                     #   predict, monitoring, incidents, retraining, reports, system
│   │   ├── core/             # config, JWT + hashing, dependencies, logging
│   │   ├── database/         # engine/session, declarative base, bootstrap
│   │   ├── models/           # 12 ORM tables
│   │   ├── schemas/          # Pydantic request/response models
│   │   ├── services/         # business logic (dataset, training, registry, deployment,
│   │   │                     #   monitoring, incident, retraining, report)
│   │   ├── ml_engine/        # preprocessing, algorithms, metrics, trainer, artifacts
│   │   ├── drift_detection/  # KS / chi-square / PSI engine
│   │   ├── monitoring/       # latency, error and labelled-performance metrics
│   │   ├── registry/         # MLflow adapter with local fallback
│   │   ├── retraining/       # package reserved for retraining policies
│   │   └── main.py
│   ├── migrations/           # Alembic
│   ├── scripts/              # sample-data generator, end-to-end demo driver
│   ├── tests/                # pytest suite
│   └── artifacts/            # model bundles + reference data (git-ignored)
├── frontend/
│   └── src/                  # 17 pages, API client, auth context, UI kit, charts
├── docker/                   # backend + frontend Dockerfiles, nginx config
├── docs/                     # architecture, database, API, roadmap, install, report outline
├── sample_data/              # generated datasets
├── docker-compose.yml
└── .env.example
```

---

## 5. The 17 screens

Login · Register · Overview · Datasets · Dataset Analysis · Model Training · Experiments · Model
Registry · Model Details · Deployments · Live Monitoring · Drift Detection · Incident Centre ·
Retraining Centre · Compare Versions · Reports · Settings

Every button calls the API. The Live Monitoring page contains a request builder that posts real
records to `POST /api/predict`.

---

## 6. Design decisions worth defending in a viva

1. **Drift is not accuracy loss.** The monitoring module only computes performance metrics from
   predictions that carry ground-truth labels (`POST /api/predict/feedback`). A drift alert alone never
   claims the model got worse.
2. **No leakage.** Imputation, scaling and one-hot encoding live inside a Scikit-learn `Pipeline` fitted
   on the training split only, and are re-applied unchanged at prediction time.
3. **The production model is never replaced automatically.** A challenger must beat the champion on the
   selection metric by a configurable margin, must not push guardrail metrics past a tolerance, and must
   then be approved by an administrator. The previous version stays available for rollback.
4. **Retraining uses the original data plus the new labelled data** — never the new data alone.
5. **Identifiers are dropped, and the drop is reported.** Constant columns, unique-per-row numeric
   columns and high-cardinality categoricals are excluded before training; the experiment results list
   what was used.
6. **Optional dependencies degrade gracefully.** No MLflow? Runs are recorded locally. No Evidently?
   The native KS/chi-square/PSI engine does the work. No XGBoost? The UI simply does not offer it.

---

## 7. Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Component and sequence diagrams, request flow, design rationale |
| [docs/DATABASE.md](docs/DATABASE.md) | ER diagram, all 12 tables, indexes, relationships |
| [docs/API.md](docs/API.md) | Every endpoint with request/response examples |
| [docs/ROADMAP.md](docs/ROADMAP.md) | The 8 development phases and their status |
| [docs/INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md) | Exact Windows 11 + VS Code + PowerShell setup |
| [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) | Final-year report structure, methodology, experimental evaluation |

---

## 8. Measured results (from the bundled demo)

| Step | Result |
|---|---|
| Dataset | 1,200 rows × 10 columns, quality score 94/100 |
| Algorithms compared | Logistic Regression, Decision Tree, Random Forest (XGBoost/SVM available) |
| Champion | Logistic Regression — F1 0.5654, accuracy 0.6542, ROC-AUC 0.7144 |
| Production traffic | 600 predictions, ~3 ms average latency |
| Drift | 4 of 8 features drifted (50% share) → **critical**, driven by `monthly_spend` (PSI 1.69) and `purchase_frequency` (PSI 1.77) |
| Retraining | Challenger trained on 1,200 original + 700 newly labelled rows — F1 0.6209 (**+0.0555**) |
| Approval | Passed acceptance, approved by an administrator, deployed as v2; v1 retained for rollback |

Reproduce it with `python scripts/seed_demo.py` and read your own numbers off the dashboard.

---

## 9. Licence and use

Built as a final-year B.Tech (AI & Data Science) project. Use it, fork it, extend it — the code is
yours. No credential is stored in the repository: everything sensitive comes from `.env`.
