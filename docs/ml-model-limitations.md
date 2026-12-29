# CivicSense — ML Model Limitations & Responsible Use

> **Important:** As of Phase 4, CivicSense does **not** include trained production Vision, NLP, or Severity models. The platform runs transparent, explicitly labelled development baselines until properly licensed, verified datasets are collected and evaluated.

---

## 1. Current Component Limitations

| Component | Current Mode | Real Limitation |
|---|---|---|
| **Computer Vision** (`dev-vision-untrained-v0.1`) | `unavailable` / `development_baseline` | Image format, integrity, dimensions, and basic brightness/contrast checks work, but **no CNN classification is performed** because no trained checkpoint is configured. Untrained weights are deliberately never invoked. |
| **NLP Analysis** (`dev-nlp-keyword-baseline-v0.1`) | `development_baseline` | Uses a static English + basic Hindi keyword/phrase lookup table. Cannot understand negation (e.g., *"no pothole here"*), sarcasm, spelling variants, regional dialects, or multi-issue narratives. Confidence is an uncalibrated heuristic capped at `0.80`. |
| **Severity Estimation** (`dev-severity-heuristic-v0.1`) | `development_baseline` | Uses category risk priors, safety-term indicators, and citizen-severity floors. Cannot measure physical depth, leak volume, traffic density, or structural risk. Always reports `high` or `moderate` uncertainty. |
| **Hybrid Reconciliation** (`hybrid-engine-v0.1`) | Orchestrator | Fixed weights (`0.55` vision / `0.45` text) are uncalibrated starting values until validated on real dual-modality data. Disagreement always forces human review. |

---

## 2. Calibration & Confidence Warnings

- Confidence scores in `development_baseline` mode are **not** calibrated probabilities of correctness.
- Even after training real PyTorch/Scikit-learn models, raw softmax/logistic outputs should undergo temperature scaling or Platt scaling on a validation set before treating them as reliable probabilities.
- Never display AI scores as official municipal determinations or guarantees.

---

## 3. Dataset & Language Gaps

- **No bundled dataset:** CivicSense deliberately ships without unverified scraped datasets or fabricated benchmark numbers.
- **Language coverage:** Text cleaning (`clean_text`) preserves Unicode scripts (including Devanagari), and the keyword baseline includes a handful of Hindi terms, but full multilingual support (Hindi, Marathi, Tamil, Telugu, Bengali, Kannada, Hinglish/code-mixed text) requires real multilingual labelled corpora and dedicated tokenization/embeddings.
- **Image quality & real-world shift:** Mobile photos taken at night, in rain, from moving vehicles, or with heavy motion blur differ significantly from clean benchmark datasets. Poor lighting and low contrast warnings are surfaced, not auto-rejected.

---

## 4. Safety & Governance Guarantees

1. AI suggestions **never** mutate citizen-submitted category, severity, complaint status, or authority/department assignments.
2. Complaints are **never** automatically rejected, closed, or deprioritized based on AI predictions.
3. Original AI predictions remain immutable in `issue_predictions`; human decisions (`accepted`, `corrected`, `rejected`) are appended separately to `prediction_review_logs` with reviewer identity and timestamp.
4. Citizen-reported `high` or `critical` severity is never silently downgraded by the heuristic estimator.
5. Future model updates should monitor disagreement rates between AI suggestions and verified human reviews (`prediction_review_logs`) to detect distribution drift and bias.

---

## 5. Recommended Next Steps Before Production ML

1. Collect or license curated civic issue datasets (with provenance, consent, and PII removal).
2. Train and evaluate MobileNetV3-Small/ResNet18, TF-IDF (or multilingual transformer), and severity models using disjoint splits.
3. Document measured per-class precision, recall, F1, confusion matrices, and failure modes.
4. Calibrate confidence scores and tune `ML_REVIEW_CONFIDENCE_THRESHOLD` empirically.
5. Move offline heavy inference to an async worker queue (e.g., Celery/RQ) only if real traffic exceeds in-process FastAPI `BackgroundTasks`.
