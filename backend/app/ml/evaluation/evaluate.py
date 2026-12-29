"""CLI evaluation utility for verified held-out CivicSense datasets."""

import argparse
import json
from pathlib import Path

from app.ml.nlp.train import load_csv_dataset
from app.ml.evaluation.metrics import compute_classification_metrics


def evaluate_nlp_artifact(*, artifact_path: Path, data_csv: Path) -> dict:
    """Evaluate a saved Scikit-learn NLP joblib artifact on an untouched test CSV."""
    import joblib

    pipeline = joblib.load(artifact_path)
    texts, y_true = load_csv_dataset(data_csv)
    y_pred = list(pipeline.predict(texts))
    labels = sorted(set(y_true) | set(str(c) for c in pipeline.classes_))
    return compute_classification_metrics(y_true, y_pred, labels=labels)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a trained CivicSense NLP artifact.")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--data-csv", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate_nlp_artifact(artifact_path=args.artifact, data_csv=args.data_csv), indent=2))


if __name__ == "__main__":
    main()
