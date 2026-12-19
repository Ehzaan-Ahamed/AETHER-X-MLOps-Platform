# AETHER-X — Final-year project report

This document is the scaffold for the written report. Every section says what to write and points at the
part of the system that produces the evidence.

---

## Chapter 1 — Introduction

**Problem.** A machine-learning model that scores well on a test set can quietly stop working once it is
in production: input distributions shift, upstream pipelines change, labels arrive late. Most student
projects stop at "train and predict", leaving the operational half of the lifecycle unaddressed.

**Aim.** Build a platform that manages the complete lifecycle — dataset intelligence, automated training,
registry, deployment, monitoring, drift detection, incident investigation and controlled retraining — and
that proves its own claims with data it produced.

**Objectives**

1. Profile an uploaded dataset automatically and quantify its quality.
2. Train, tune and compare multiple algorithms without leaking test information.
3. Serve the winning model behind a real, logged prediction API.
4. Detect distribution drift statistically and separate it from performance loss.
5. Retrain only with human approval, and keep the previous model available for rollback.

## Chapter 2 — Literature and background

Cover: MLOps lifecycle (Sculley et al., *Hidden Technical Debt in Machine Learning Systems*), concept drift
taxonomy (Gama et al.), statistical two-sample tests (Massey 1951 for KS; Pearson for χ²), PSI as an
industry stability measure, and the champion/challenger pattern. Position AETHER-X as an integration of
these ideas rather than a new algorithm.

## Chapter 3 — System analysis and design

* Use-case diagram: five actors — viewer, ML engineer, administrator, monitoring scheduler, background worker.
* Architecture diagram and sequence diagram: `docs/ARCHITECTURE.md` §1 and §3 (Mermaid renders on GitHub).
* ER diagram and table definitions: `docs/DATABASE.md`.
* Design decisions table: `README.md` §6 — reuse this almost verbatim.

## Chapter 4 — Implementation

| Section | Cover | Evidence in code |
|---|---|---|
| 4.1 Backend skeleton | FastAPI routers, dependency injection, JWT, role guards | `app/main.py`, `app/core/deps.py` |
| 4.2 Dataset engine | Validation, profiling, quality scoring, recommendation rules | `app/ml_engine/preprocessing.py` |
| 4.3 ML engine | Pipeline construction, Optuna, metric direction, artifact bundle | `app/ml_engine/trainer.py` |
| 4.4 Registry & deployment | Versioning, artifact cache, activation, rollback | `app/services/registry_service.py`, `deployment_service.py` |
| 4.5 Monitoring & drift | KS/χ²/PSI, thresholds, severity, windows | `app/drift_detection/detector.py` |
| 4.6 Incidents | Rule thresholds + Isolation Forest, evidence storage | `app/services/incident_service.py` |
| 4.7 Retraining | Acceptance criteria, human approval, audit log | `app/services/retraining_service.py` |
| 4.8 Frontend | 17 screens, design system, live polling | `frontend/src/pages/*` |

## Chapter 5 — Testing

* Unit/integration: 47 pytest tests — list them from `backend/tests/` with what each asserts.
* End-to-end: `scripts/seed_demo.py` output, pasted in full.
* Include a screenshot table: Overview, Dataset Analysis, Experiments, Drift, Retraining.

## Chapter 6 — Experimental evaluation

Use the table below, then re-run `seed_demo.py` and replace the numbers with your own run so the report
matches your machine.

### 6.1 Dataset profile

| Property | Value |
|---|---|
| Rows / columns | 1,200 / 10 |
| Numeric / categorical features | 5 / 4 (plus an identifier column, dropped) |
| Missing values | 0 |
| Duplicate rows | 0 |
| Quality score | 94 / 100 (excellent) |
| Target balance | 35% positive class |

### 6.2 Algorithm comparison (5-fold-free, single held-out 20% split, Optuna 5 trials each)

| Algorithm | Accuracy | Precision | Recall | F1 | ROC-AUC | Train time |
|---|---|---|---|---|---|---|
| Logistic Regression | 0.6542 | 0.5047 | 0.6429 | 0.5654 | 0.7144 | ~3 s |
| Random Forest | 0.6458 | 0.4952 | 0.5600 | 0.5254 | 0.6950 | ~6 s |
| Decision Tree | 0.5750 | 0.3680 | 0.2980 | 0.3290 | 0.5623 | ~1 s |

**Discussion point:** the simplest model won. With 8 usable features and 960 training rows, the tree-based
models overfit; this is exactly why the platform compares rather than assumes.

### 6.3 Drift detection

| Feature | Test | Statistic | p-value | PSI | Verdict |
|---|---|---|---|---|---|
| purchase_frequency | KS | 0.4879 | 2.66e-80 | 1.766 | drifted |
| monthly_spend | KS | 0.4519 | 1.73e-68 | 1.687 | drifted |
| support_calls | KS | 0.4198 | 7.39e-59 | 1.502 | drifted |
| satisfaction_score | KS | 0.3169 | 2.82e-33 | 0.567 | drifted |
| region | χ² | 7.1563 | 6.71e-02 | 0.020 | stable |
| tenure_months | KS | 0.0323 | 8.23e-01 | 0.019 | stable |

Drift share 50% (4 of 8) → severity **critical**. Note in the report that PSI and the p-value agree here,
and explain what a disagreement would mean (large sample → tiny p-value with negligible effect size).

### 6.4 Retraining outcome

| Model | F1 | Accuracy | Precision | Recall |
|---|---|---|---|---|
| Champion (v1, 1,200 rows) | 0.5654 | 0.6542 | 0.5047 | 0.6429 |
| Challenger (v2, 1,200 + 700 labelled rows) | 0.6209 | 0.6658 | 0.6303 | 0.6118 |
| Δ | **+0.0555** | +0.0116 | +0.1256 | −0.0311 |

Acceptance: primary improvement ≥ 0.01 ✅, recall drop ≤ 0.05 ✅, precision/f1 guardrails ✅ → approved and
deployed. The −0.031 recall is the honest trade-off to discuss: precision rose far more than recall fell.

### 6.5 Performance

* Prediction latency: ~3 ms per request (100-row batch, SQLite, 8 features).
* Drift run over 600 records: sub-second.
* Training (4 algorithms, 5 Optuna trials each): ~20 s on a laptop CPU.

### 6.6 Threats to validity

Small synthetic dataset; single train/test split (a k-fold average would tighten the estimates); SQLite
rather than PostgreSQL in the demo run; in-process background workers rather than a queue.

## Chapter 7 — Conclusion and future work

Summarise the five objectives against the measured results. Future work: streaming ingestion, scheduled
drift sweeps, SHAP-based drift attribution, multi-tenant projects, model cards.

## Appendices

A. Full API reference — `docs/API.md`
B. Database schema — `docs/DATABASE.md`
C. Installation guide — `docs/INSTALL_WINDOWS.md`
D. Test list and output — `pytest -v`
E. Source listing (repository zip)

## Viva questions to prepare

1. *Why is drift not the same as accuracy loss?* Because the relationship between features and target may
   be unchanged; only labelled data can prove a performance drop. Show `monitoring/performance.py`.
2. *How do you prevent data leakage?* The preprocessor is a pipeline step fitted inside each CV fold and on
   the training split only; the test split is touched once, at evaluation.
3. *Why not retrain automatically on drift?* Drift can be benign, and unlabelled retraining can make things
   worse. Hence: recommendation → challenger → acceptance → human approval.
4. *What happens if the artifact file is deleted?* `deployment_service._load_bundle` raises 409, so the
   version cannot be activated and predictions fail loudly instead of silently.
5. *Why store reference data as CSV?* It is diffable, human-readable and small (≤2,000 rows); a binary
   format would gain nothing at this scale.
6. *How would you scale it?* Swap `BackgroundTasks` for Celery + Redis, move artifacts to S3/MinIO, put
   PostgreSQL behind a connection pooler, and cache pipelines per worker process.
