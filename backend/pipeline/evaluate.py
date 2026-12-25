"""Evaluation metrics for a rare-class fraud problem.

Accuracy is deliberately *not* reported as a headline number: approving every
payment scores >99% accuracy when fraud is under 1%, so it is meaningless here.
We report precision, recall, F1, PR-AUC (average precision), ROC-AUC, the
false-positive rate, and the rupee impact of the decisions.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def binary_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_score: np.ndarray | None = None,
) -> dict:
    """Return the core classification metrics for a flagged/not-flagged decision."""
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    neg = tn + fp
    metrics = {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "true_positives": int(tp),
        "false_positives": int(fp),
        "false_negatives": int(fn),
        "true_negatives": int(tn),
        "false_positive_rate": round(float(fp / neg), 5) if neg else 0.0,
    }
    if y_score is not None:
        y_score = np.asarray(y_score, dtype=float)
        if len(np.unique(y_true)) > 1:
            metrics["pr_auc"] = round(float(average_precision_score(y_true, y_score)), 4)
            metrics["roc_auc"] = round(float(roc_auc_score(y_true, y_score)), 4)
        else:
            metrics["pr_auc"] = None
            metrics["roc_auc"] = None
    return metrics


def rupee_impact(
    amounts: np.ndarray, y_true: np.ndarray, y_pred: np.ndarray
) -> dict:
    """Rupees saved (fraud caught) versus rupees of genuine payments delayed."""
    amounts = np.asarray(amounts, dtype=float)
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)

    caught = y_pred & y_true
    friction = y_pred & (1 - y_true)
    missed = (1 - y_pred) & y_true

    return {
        "value_fraud_caught": round(float(amounts[caught].sum()), 2),
        "value_fraud_missed": round(float(amounts[missed].sum()), 2),
        "value_genuine_delayed": round(float(amounts[friction].sum()), 2),
        "fraud_events_caught": int(caught.sum()),
        "fraud_events_missed": int(missed.sum()),
        "genuine_events_delayed": int(friction.sum()),
    }


def latency_stats(latencies_ms: list[float] | np.ndarray) -> dict:
    """Percentile latency summary (blueprint target: p95 < 200 ms)."""
    arr = np.asarray(latencies_ms, dtype=float)
    if arr.size == 0:
        return {}
    return {
        "mean_ms": round(float(arr.mean()), 3),
        "p50_ms": round(float(np.percentile(arr, 50)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "p99_ms": round(float(np.percentile(arr, 99)), 3),
        "max_ms": round(float(arr.max()), 3),
    }


def threshold_for_fpr(
    y_true: np.ndarray, y_score: np.ndarray, target_fpr: float = 0.01
) -> float:
    """Smallest threshold whose false-positive rate is <= ``target_fpr``.

    The blueprint wants <1% of genuine payments flagged, so this picks the
    operating point that respects that budget.
    """
    y_true = np.asarray(y_true).astype(int)
    y_score = np.asarray(y_score, dtype=float)
    order = np.argsort(-y_score)
    sorted_scores = y_score[order]
    sorted_true = y_true[order]

    genuine_total = int((y_true == 0).sum())
    if genuine_total == 0:
        return 0.5

    cum_fp = np.cumsum(sorted_true == 0)
    allowed = int(np.floor(target_fpr * genuine_total))
    # Find the last index where cumulative false positives still fit the budget.
    ok = np.nonzero(cum_fp <= allowed)[0]
    if len(ok) == 0:
        return float(sorted_scores[0]) + 1e-6
    return float(sorted_scores[ok[-1]])
