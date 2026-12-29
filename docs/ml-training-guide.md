# CivicSense — ML Training & Evaluation Guide

> **Data Ethics & Licensing Notice:** CivicSense does **not** bundle any scraped, unverified, or synthetic production datasets, and never trains on citizen complaint images without explicit consent, anonymization, and privacy review.

---

## 1. Canonical Labels

All supervised datasets must use the exact category names seeded in PostgreSQL (`issue_categories`):

1. `Pothole`
2. `Garbage`
3. `Broken Streetlight`
4. `Water Leakage`
5. `Damaged Road`
6. `Drainage Problem`
7. `Other`

Severity labels: `low`, `medium`, `high`, `critical`.

---

## 2. Dataset Provenance Checklist (Required Before Training)

Before introducing any dataset into `backend/ml_artifacts/` or running training scripts:
- Confirm license permits your intended research/production use.
- Record source name, URL/reference, collection date, and license in the sidecar `--dataset-name` argument.
- Strip PII (faces, license plates, personal phone numbers) and avoid using raw private citizen uploads without explicit consent.
- Check class balance, lighting diversity, weather diversity, and regional road/infrastructure representation.
- Create **disjoint** `train` / `val` / `test` splits **before** augmentation so near-duplicates or photos of the same street never leak across splits.

---

## 3. Training the Computer Vision Model (PyTorch)

### Required Directory Layout
```text
verified_vision_dataset/
├── train/
│   ├── Pothole/
│   ├── Garbage/
│   ├── Broken Streetlight/
│   ├── Water Leakage/
│   ├── Damaged Road/
│   ├── Drainage Problem/
│   └── Other/
├── val/
│   └── <same class folders>/
└── test/
    └── <same class folders>/
```
Supported image extensions: `.jpg`, `.jpeg`, `.png`, `.webp`.

### CLI Command (run from `backend/` with `.venv` active)
```bash
python -m app.ml.vision.train \
  --data-dir /path/to/verified_vision_dataset \
  --arch mobilenet_v3_small \
  --epochs 10 \
  --batch-size 16 \
  --lr 0.0003 \
  --seed 42 \
  --dataset-name "<dataset-name-and-license>" \
  --output-name vision_mobilenet_v1.pt
```
Optional flags: `--arch resnet18`, `--no-pretrained` (offline/weightless check only).

Outputs saved inside `backend/ml_artifacts/` (gitignored):
- `vision_mobilenet_v1.pt` (`arch`, `classes`, `state_dict`)
- `vision_mobilenet_v1.pt.meta.json` (version, dataset name, split counts, seed, best val accuracy, held-out test precision/recall/F1/confusion matrix)

---

## 4. Training the NLP Classifier (Scikit-learn TF-IDF + LogisticRegression)

### Required CSV Schema
UTF-8 CSV with columns `text` and `label` (at least 10 valid rows; stratified split used automatically when every class has ≥ 2 samples):
```csv
text,label
"Deep pothole blocking the left lane near the crossing",Pothole
"Garbage heap uncollected for three days behind the market",Garbage
```

### CLI Command
```bash
python -m app.ml.nlp.train \
  --data-csv /path/to/verified_complaints.csv \
  --dataset-name "<dataset-name-and-license>" \
  --output-name nlp_tfidf_v1.joblib \
  --seed 42
```

Outputs saved inside `backend/ml_artifacts/`:
- `nlp_tfidf_v1.joblib`
- `nlp_tfidf_v1.joblib.meta.json` (honest held-out test metrics + confusion matrix)

### Standalone Evaluation on an Untouched Test CSV
```bash
python -m app.ml.evaluation.evaluate \
  --artifact ./ml_artifacts/nlp_tfidf_v1.joblib \
  --data-csv /path/to/held_out_test.csv
```

---

## 5. Training the Severity Classifier (Template)

A reliable severity model requires **human-verified severity ground truth** annotated by municipal engineers.

Required CSV columns: `text`, `severity` (`low` | `medium` | `high` | `critical`).

```bash
python -m app.ml.severity.train \
  --data-csv /path/to/verified_severity.csv \
  --dataset-name "<dataset-name-and-license>" \
  --output-name severity_clf_v1.joblib \
  --seed 42
```

---

## 6. Deploying Trained Artifacts Safely

1. Copy only reviewed `.pt` / `.joblib` files and their `.meta.json` sidecars into `ML_MODEL_DIR` (`backend/ml_artifacts/`).
2. Configure filenames (basenames **only** — no slashes or `..`) in `backend/.env`:
   ```env
   ML_VISION_CHECKPOINT=vision_mobilenet_v1.pt
   ML_NLP_ARTIFACT=nlp_tfidf_v1.joblib
   ML_SEVERITY_ARTIFACT=severity_clf_v1.joblib
   ```
3. Restart FastAPI and verify `GET /api/v1/ml/health` and `GET /api/v1/ml/models` (as a government/admin user) show `mode: "trained"` and `artifact_loaded: true`.
4. Never commit `backend/ml_artifacts/`, datasets, or evaluation dumps containing personal text/images to Git (already excluded by `.gitignore`).
