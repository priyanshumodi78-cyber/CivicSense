# CivicSense — Hybrid AI/ML Architecture (Phase 4)

> **Status:** Modular Hybrid AI/ML architecture implemented and integrated (`alembic` revision **`0004_ai_predictions`**).
> **Model Training Status:** **Development Baseline Mode** — No verified labelled dataset or trained production checkpoint is shipped with CivicSense yet. All outputs from development baselines are explicitly labelled `prediction_mode: "development_baseline"` and require human verification.

---

## 1. Design Principles

1. **Decoupled ML Layer:** All preprocessing, model loading, training scripts, evaluation metrics, and hybrid reconciliation live under `backend/app/ml/`, separate from FastAPI routers and Pydantic schemas.
2. **Human-in-the-Loop Safety:** AI predictions are strictly **suggestions**. The ML service **never** overwrites `civic_issues.category_id`, `severity`, `status`, or authority/department assignments, and **never** auto-rejects or deprioritizes any complaint.
3. **Radical Honesty:** No untrained CNN weights are ever used for classification. No keyword matcher is presented as a trained NLP model. No accuracy metrics or benchmark curves are fabricated.
4. **Resilient Non-Blocking Execution:** Complaint creation (`POST /api/v1/issues/`) succeeds regardless of whether ML is enabled, unavailable, or fails. Automatic prediction runs inside FastAPI `BackgroundTasks` with its own scoped SQLAlchemy session.
5. **Strict RBAC & Privacy:** Prediction details, modality breakdowns (`image_prediction`, `text_prediction`), internal error strings, and human-review audit logs are restricted to authorized government officials/admins with duty scope over the complaint. Citizens receive sanitized suggestion summaries only.

---

## 2. Module Layout (`backend/app/ml/`)

```text
backend/app/ml/
├── config.py                  # Canonical 7 categories, severity levels, version constants, seed helper
├── registry/
│   └── model_registry.py      # Safe artifact path resolver (blocks traversal), sidecar metadata loader
├── vision/
│   ├── preprocessing.py       # Pillow integrity/format/dim checks, quality report, ImageNet transforms
│   ├── model.py               # Transfer-learning builders (MobileNetV3-Small, ResNet18)
│   ├── dataset.py             # Validated train/val/test ImageFolder layout checker
│   ├── train.py               # Offline reproducible PyTorch transfer-learning CLI trainer
│   └── predict.py             # Safe inference wrapper (returns unavailable/category=None when untrained)
├── nlp/
│   ├── preprocessing.py       # Unicode/Devanagari-safe text normalization (`clean_text`)
│   ├── train.py               # Offline Scikit-learn TF-IDF + LogisticRegression CLI trainer
│   └── predict.py             # Trained pipeline loader OR transparent keyword/phrase dev baseline
├── severity/
│   ├── features.py            # Feature extractor (category risk prior, urgency terms, agreement flags)
│   ├── train.py               # Offline severity classifier training template (CSV-driven)
│   └── predict.py             # Provisional heuristic estimator with explicit uncertainty
├── hybrid/
│   ├── reconciliation.py      # Weighted fusion (0.55 vision / 0.45 text) & disagreement detection
│   └── predictor.py           # Central `run_hybrid_prediction` orchestrator
└── evaluation/
    ├── metrics.py             # Precision, recall, macro/weighted F1, confusion matrix (held-out only)
    └── evaluate.py            # CLI evaluator for saved NLP joblib artifacts
```

---

## 3. Component Behavior

### A. Computer Vision (`app.ml.vision`)
- Supports **MobileNetV3-Small** (default) and **ResNet18** transfer learning across the 7 seeded categories (`Pothole`, `Garbage`, `Broken Streetlight`, `Water Leakage`, `Damaged Road`, `Drainage Problem`, `Other`).
- Every attached image is validated via Pillow (`JPEG`, `PNG`, `WebP`, integrity `verify()`, dimension bounds `ML_MIN_IMAGE_DIM`–`ML_MAX_IMAGE_DIM`) and scored for objective quality issues (low-light, overexposed, low-contrast).
- When `ML_VISION_CHECKPOINT` is unset (current state): returns `status="unavailable"`, `mode="development_baseline"`, `category=None`, `confidence=None`, `model_version="dev-vision-untrained-v0.1"`. Untrained CNN weights are **never** executed to guess categories.

### B. NLP Complaint Analysis (`app.ml.nlp`)
- Unicode-safe normalization (`NFKC`, lowercase, preserves Devanagari and other Indian scripts for future multilingual support).
- When `ML_NLP_ARTIFACT` points to a valid `.joblib` inside `ML_MODEL_DIR`, runs the trained Scikit-learn TF-IDF + LogisticRegression pipeline.
- When unset and `ML_DEV_BASELINE_ENABLED=true`: runs a transparent English + basic Hindi keyword/phrase baseline (`dev-nlp-keyword-baseline-v0.1`) with conservative, uncalibrated heuristic confidence capped at `0.80`.

### C. Severity Estimation (`app.ml.severity`)
- Levels: `low`, `medium`, `high`, `critical`.
- Combines category risk prior, text safety/urgency terms (e.g., `live wire`, `collapse`, `accident`, `school`, `hospital`), description length, modality agreement, and citizen-reported severity.
- Never silently downgrades citizen-reported `high` or `critical` issues.
- Reports explicit `uncertainty` (`high` whenever dual trained verification is unavailable; `moderate` when both trained models agree).

### D. Hybrid Reconciliation Engine (`app.ml.hybrid`)
- Uses `VISION_WEIGHT = 0.55` and `TEXT_WEIGHT = 0.45` when both modalities complete.
- **Agreement:** weighted average confidence; `requires_human_review = True` if either modality is not `"trained"` or combined confidence is below `ML_REVIEW_CONFIDENCE_THRESHOLD` (`0.85`).
- **Disagreement:** selects higher weighted modality provisionally and **always** sets `requires_human_review = True` with an explanation listing both predictions.
- **Single Modality Missing/Unavailable:** uses the available modality and explains why the other was skipped or unavailable.
- **Both Unavailable/Failed:** `predicted_category = None`, `requires_human_review = True`.

---

## 4. End-to-End Prediction & Human Review Workflow

```mermaid
flowchart LR
    Submit["Citizen / Official Submits Complaint"] --> DB1["Persist civic_issues (201 Created)"]
    DB1 --> BG["FastAPI BackgroundTasks (Non-blocking)"]
    BG --> LoadImg["Load Validated Local Image (if any)"]
    LoadImg --> Hybrid["run_hybrid_prediction()"]
    Hybrid --> Vision["Vision: Validate + Optional Checkpoint"]
    Hybrid --> NLP["NLP: Trained TF-IDF or Dev Keyword Baseline"]
    Vision --> Recon["Reconcile Categories + Disagreement Check"]
    NLP --> Recon
    Recon --> Sev["Estimate Provisional Severity + Uncertainty"]
    Sev --> Persist["Insert issue_predictions (is_latest=true; preserve history)"]
    Persist --> CitizenView["Citizen UI: Sanitized Suggestion Banner"]
    Persist --> GovView["Government UI: Full Breakdown + Review Form"]
    GovView --> Review["POST /api/v1/ml/predictions/{id}/review"]
    Review --> Audit["Append prediction_review_logs (Original AI output immutable)"]
```

---

## 5. Safe Artifact Loading & Configuration

| Env Variable | Default | Purpose |
|---|---|---|
| `ML_ENABLED` | `true` | Master toggle for hybrid predictions |
| `ML_AUTO_PREDICT_ON_CREATE` | `true` | Trigger non-blocking prediction after `POST /api/v1/issues/` |
| `ML_DEV_BASELINE_ENABLED` | `true` | Enable clearly labelled development baselines when artifacts are absent |
| `ML_MODEL_DIR` | `./ml_artifacts` | Root directory for artifacts (gitignored; relative paths anchored under `backend/`) |
| `ML_VISION_CHECKPOINT` | `None` | Safe filename (no `/`, no `..`) of trained PyTorch `.pt` inside `ML_MODEL_DIR` |
| `ML_VISION_ARCH` | `mobilenet_v3_small` | Default vision architecture (`mobilenet_v3_small` or `resnet18`) |
| `ML_NLP_ARTIFACT` | `None` | Safe filename of trained Scikit-learn `.joblib` inside `ML_MODEL_DIR` |
| `ML_SEVERITY_ARTIFACT` | `None` | Safe filename of trained severity `.joblib` inside `ML_MODEL_DIR` |
| `ML_DEVICE` | `cpu` | Inference device (`cpu`, `cuda`, etc.) |
| `ML_MIN_IMAGE_DIM` / `ML_MAX_IMAGE_DIM` | `32` / `8192` | Image dimension validation bounds |
| `ML_REVIEW_CONFIDENCE_THRESHOLD` | `0.85` | Confidence threshold below which human review is required |
| `RATE_LIMIT_ML_PREDICT_MAX` | `15` | Per-user manual prediction retry limit per window |
| `RATE_LIMIT_ML_PREDICT_WINDOW_SECONDS` | `60` | Rate limit window in seconds |

`resolve_safe_artifact()` strictly enforces basename regex `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`, rejects `..`, verifies `candidate.parent == model_dir`, and never exposes absolute filesystem paths in API responses.
