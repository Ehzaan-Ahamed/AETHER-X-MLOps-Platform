# AETHER-X — Development roadmap

The eight phases from the project brief, with what was built and how it is verified.

| Phase | Scope | Status | Verified by |
|---|---|---|---|
| **1. Foundation** | Repo layout, config, FastAPI app, SQLAlchemy + Alembic, JWT auth, React shell | ✅ done | `tests/test_auth.py` (7 tests), `alembic upgrade head` |
| **2. Dataset management** | CSV/Excel upload with validation, profiling, quality score, preview, recommendations | ✅ done | `tests/test_datasets.py` (6 tests) |
| **3. Automated ML** | 5 classifiers / 4 regressors, Optuna tuning, leakage-safe pipelines, metric comparison, winner selection | ✅ done | `tests/test_training.py` (6 tests), demo run F1 0.5654 |
| **4. Model registry** | Versioned artifacts, champion/challenger roles, metric history, MLflow adapter with local fallback | ✅ done | `tests/test_training.py`, registry UI |
| **5. Deployment** | Real prediction API, artifact cache, prediction logging, activate / rollback | ✅ done | `tests/test_prediction.py` (7 tests) |
| **6. Monitoring** | Volume, latency percentiles, error rate, labelled performance, drift engine (KS / χ² / PSI), monitoring windows | ✅ done | `tests/test_drift.py` (5 tests) |
| **7. Retraining** | Recommendations, challenger training on original + new labelled data, acceptance criteria, human approval, rollback path | ✅ done | `tests/test_retraining.py` (5 tests) |
| **8. Integration** | 17-screen frontend, 9 reports (CSV/PDF), Docker Compose, docs, end-to-end demo script | ✅ done | `tests/test_workflow.py`, `scripts/seed_demo.py` |

## Verified end-to-end result

```
dataset #1: 1200 rows x 10 columns, quality 94.0
best: Logistic Regression — f1 = 0.5654
deployment #1 active
600 predictions recorded (avg latency 3.0 ms)
drift share 50.00% over 8 features -> critical
[CRITICAL] Data drift detected — Customer Churn v1
retraining #1 status: pending_approval
  primary gain: 0.0555   (champion f1 0.5654 → challenger 0.6209)
  passed acceptance: True
approved -> deployed
```

## Deliberate scope decisions

| Decision | Reason | Where the limitation is documented |
|---|---|---|
| `BackgroundTasks` instead of Celery | Zero extra infrastructure for a single-machine demo; the service layer already opens its own sessions, so swapping the dispatcher is a one-line change | `docs/ARCHITECTURE.md` §8 |
| Native KS/χ²/PSI engine as the drift source of truth | Deterministic, reproducible results for the report; Evidently runs as an optional cross-check | `docs/ARCHITECTURE.md` §6 |
| SQLite fallback | Lets the reviewer clone and run without installing PostgreSQL | `README.md` §3.1 |
| No LLM by default | Incident explanations must be grounded in stored evidence; the deterministic narrative is always available | `app/services/incident_service.py` |

## If you want to extend it

1. **Real streaming** — replace the polling frontend with Server-Sent Events from a Redis pub/sub channel fed by the prediction path.
2. **Scheduled drift runs** — a cron job hitting `POST /api/monitoring/drift/run` per active deployment.
3. **Feature-level drift attribution** — SHAP values per drifted feature to explain *which* prediction changed.
4. **Multi-tenant projects** — add a `projects` table and scope datasets/models by project id.
5. **Model cards** — generate a PDF model card per version from the metadata already stored with each artifact.
