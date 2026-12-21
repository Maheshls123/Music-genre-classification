"""
Evaluation Metrics Utilities for Music Genre Classification
Computes Confusion Matrix, Precision, Recall, F1-Score, and Classification Report
using NumPy for zero-dependency reliability and mathematical exactness.
"""

import numpy as np

def compute_confusion_matrix(y_true, y_pred, num_classes=10):
    """Computes (num_classes, num_classes) confusion matrix where rows are actual and columns are predicted."""
    cm = np.zeros((num_classes, num_classes), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    return cm

def compute_classification_metrics(y_true, y_pred, target_names=None):
    """
    Computes per-class and macro/weighted average Precision, Recall, and F1-Score.
    Returns a detailed dictionary matching scikit-learn's classification_report format.
    """
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    num_classes = len(target_names) if target_names else int(max(np.max(y_true), np.max(y_pred)) + 1)
    if target_names is None:
        target_names = [f"Class {i}" for i in range(num_classes)]

    cm = compute_confusion_matrix(y_true, y_pred, num_classes=num_classes)
    report = {}
    precisions = []
    recalls = []
    f1s = []
    supports = []

    for i, name in enumerate(target_names):
        tp = cm[i, i]
        fp = np.sum(cm[:, i]) - tp
        fn = np.sum(cm[i, :]) - tp
        support = int(np.sum(cm[i, :]))

        precision = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        recall = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        report[name] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1-score": round(f1, 4),
            "support": support
        }
        precisions.append(precision)
        recalls.append(recall)
        f1s.append(f1)
        supports.append(support)

    total_samples = int(np.sum(supports))
    accuracy = float(np.sum(np.diag(cm)) / total_samples) if total_samples > 0 else 0.0

    report["accuracy"] = round(accuracy, 4)

    # Macro average
    report["macro avg"] = {
        "precision": round(float(np.mean(precisions)), 4),
        "recall": round(float(np.mean(recalls)), 4),
        "f1-score": round(float(np.mean(f1s)), 4),
        "support": total_samples
    }

    # Weighted average
    if total_samples > 0:
        weighted_p = float(np.sum(np.array(precisions) * np.array(supports)) / total_samples)
        weighted_r = float(np.sum(np.array(recalls) * np.array(supports)) / total_samples)
        weighted_f1 = float(np.sum(np.array(f1s) * np.array(supports)) / total_samples)
    else:
        weighted_p, weighted_r, weighted_f1 = 0.0, 0.0, 0.0

    report["weighted avg"] = {
        "precision": round(weighted_p, 4),
        "recall": round(weighted_r, 4),
        "f1-score": round(weighted_f1, 4),
        "support": total_samples
    }

    return report, cm
