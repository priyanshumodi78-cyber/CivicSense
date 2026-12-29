"""Honest classification evaluation metrics (precision, recall, F1, confusion matrix)."""

from typing import Any, cast

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix


def compute_classification_metrics(
    y_true: list[str],
    y_pred: list[str],
    *,
    labels: list[str],
) -> dict[str, Any]:
    """Compute real evaluation metrics on held-out labelled data only."""
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must be non-empty lists of equal length.")

    raw_report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        output_dict=True,
        zero_division=0,
    )
    if not isinstance(raw_report, dict):
        raise TypeError("Expected classification_report(output_dict=True) to return a dict.")
    report = cast(dict[str, dict[str, Any]], raw_report)
    macro_avg = report["macro avg"]
    weighted_avg = report["weighted avg"]
    matrix = confusion_matrix(y_true, y_pred, labels=labels).tolist()
    return {
        "samples": len(y_true),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(macro_avg["precision"]), 4),
        "macro_recall": round(float(macro_avg["recall"]), 4),
        "macro_f1": round(float(macro_avg["f1-score"]), 4),
        "weighted_f1": round(float(weighted_avg["f1-score"]), 4),
        "labels": labels,
        "confusion_matrix": matrix,
        "per_class": {
            lbl: {
                "precision": round(float(report[lbl]["precision"]), 4),
                "recall": round(float(report[lbl]["recall"]), 4),
                "f1": round(float(report[lbl]["f1-score"]), 4),
                "support": int(report[lbl]["support"]),
            }
            for lbl in labels
            if lbl in report
        },
    }
