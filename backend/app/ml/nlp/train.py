"""Offline reproducible Scikit-learn TF-IDF + LogisticRegression training pipeline.

Usage (requires a verified CSV with `text` and `label` columns):
    python -m app.ml.nlp.train \
        --data-csv /path/to/verified_complaints.csv \
        --dataset-name "your-dataset-name-and-license" \
        --output-name nlp_tfidf_v1.joblib
"""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.ml.config import CIVIC_CATEGORIES, get_model_dir, set_global_seed
from app.ml.evaluation.metrics import compute_classification_metrics
from app.ml.nlp.preprocessing import clean_text


def load_csv_dataset(csv_path: Path) -> tuple[list[str], list[str]]:
    texts: list[str] = []
    labels: list[str] = []
    with csv_path.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "text" not in reader.fieldnames or "label" not in reader.fieldnames:
            raise ValueError("CSV must contain 'text' and 'label' columns.")
        for row in reader:
            cleaned = clean_text(row.get("text"))
            label = (row.get("label") or "").strip()
            if cleaned.is_empty:
                continue
            if label not in CIVIC_CATEGORIES:
                raise ValueError(f"Unsupported label {label!r}. Expected one of {CIVIC_CATEGORIES}.")
            texts.append(cleaned.normalized)
            labels.append(label)
    if len(texts) < 10:
        raise ValueError("At least 10 valid labelled records are required for split training.")
    return texts, labels


def train_nlp_classifier(
    *,
    data_csv: Path,
    dataset_name: str,
    output_name: str = "nlp_tfidf.joblib",
    seed: int = 42,
    test_size: float = 0.2,
) -> dict:
    """Train and evaluate a TF-IDF + LogisticRegression text classifier safely."""
    set_global_seed(seed)
    texts, labels = load_csv_dataset(data_csv)

    unique_labels = sorted(set(labels))
    stratify = labels if all(labels.count(lbl) >= 2 for lbl in unique_labels) else None

    X_train, X_test, y_train, y_test = train_test_split(
        texts,
        labels,
        test_size=test_size,
        random_state=seed,
        stratify=stratify,
    )

    pipeline = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=1,
                    sublinear_tf=True,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=seed,
                ),
            ),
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
        "component": "nlp",
        "architecture": "tfidf_logreg",
        "model_version": f"nlp-tfidf-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        "dataset_name": dataset_name,
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "classes": unique_labels,
        "seed": seed,
        "test_metrics": metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    Path(f"{artifact_path}.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Train CivicSense Scikit-learn NLP classifier.")
    parser.add_argument("--data-csv", type=Path, required=True)
    parser.add_argument("--dataset-name", type=str, required=True)
    parser.add_argument("--output-name", type=str, default="nlp_tfidf.joblib")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(
        json.dumps(
            train_nlp_classifier(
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
