"""Offline severity classifier training template for future labelled datasets.

A reliable severity model requires human-labelled severity ground truth reviewed by
municipal engineers; no fabricated dataset is included in CivicSense.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import csv

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.ml.config import SEVERITY_LEVELS, get_model_dir, set_global_seed
from app.ml.evaluation.metrics import compute_classification_metrics
from app.ml.nlp.preprocessing import clean_text


def train_severity_classifier(
    *,
    data_csv: Path,
    dataset_name: str,
    output_name: str = "severity_clf.joblib",
    seed: int = 42,
) -> dict:
    """Train a Scikit-learn severity estimator from verified labelled CSV (`text`, `severity`)."""
    set_global_seed(seed)
    texts: list[str] = []
    labels: list[str] = []
    with data_csv.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "text" not in reader.fieldnames or "severity" not in reader.fieldnames:
            raise ValueError("CSV must contain 'text' and 'severity' columns.")
        for row in reader:
            cleaned = clean_text(row.get("text"))
            sev = (row.get("severity") or "").strip().lower()
            if cleaned.is_empty:
                continue
            if sev not in SEVERITY_LEVELS:
                raise ValueError(f"Unsupported severity {sev!r}. Expected {SEVERITY_LEVELS}.")
            texts.append(cleaned.normalized)
            labels.append(sev)

    if len(texts) < 10:
        raise ValueError("At least 10 valid labelled records are required.")

    unique_labels = sorted(set(labels))
    stratify = labels if all(labels.count(lbl) >= 2 for lbl in unique_labels) else None
    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=seed, stratify=stratify
    )
    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=seed)),
        ]
    )
    pipeline.fit(X_train, y_train)
    y_pred = [str(p) for p in pipeline.predict(X_test)]

    metrics = compute_classification_metrics(list(y_test), y_pred, labels=unique_labels)
    model_dir = get_model_dir()
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = model_dir / output_name
    joblib.dump(pipeline, artifact_path)

    meta = {
        "component": "severity",
        "architecture": "tfidf_logreg",
        "model_version": f"severity-tfidf-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        "dataset_name": dataset_name,
        "seed": seed,
        "test_metrics": metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    Path(f"{artifact_path}.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Train CivicSense severity classifier.")
    parser.add_argument("--data-csv", type=Path, required=True)
    parser.add_argument("--dataset-name", type=str, required=True)
    parser.add_argument("--output-name", type=str, default="severity_clf.joblib")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(
        json.dumps(
            train_severity_classifier(
                data_csv=args.data_csv,
                dataset_name=args.dataset_name,
                output_name=args.output_name,
                seed=args.seed,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
