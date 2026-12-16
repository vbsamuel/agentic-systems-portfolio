"""Learn task-specific Bernoulli reward estimates from curated evidence.

A task is the context and a deployment fingerprint identifies an arm. Each
verified outcome contributes once. Callers must authenticate the evidence and
define a consistent reward before ingestion. A verified failure is a zero.
This module neither selects a deployment nor changes its permissions.
"""

import math
import re
from typing import Any

_TASKS = ("repair", "catalog", "diagnosis")
_FIELDS = {"task", "deployment_sha256", "evidence_sha256", "verified", "outcome"}
_DIGEST = re.compile(r"[0-9a-f]{64}")
_Counts = dict[str, tuple[int, int]]


def _counts(records: list[dict[str, Any]], task: str, seen: set[str]) -> _Counts:
    """Check all rows, including other contexts, then count task successes and trials."""
    if not isinstance(records, list) or task not in _TASKS:
        raise ValueError("expected a list of observations and a supported task")
    counts: _Counts = {}
    for row in records:
        if not isinstance(row, dict) or row.keys() != _FIELDS:
            raise ValueError("unexpected observation fields")
        if row["verified"] is not True or row["task"] not in _TASKS:
            raise ValueError("unverified observation or unsupported task")
        outcome = row["outcome"]
        if type(outcome) is not int or outcome not in (0, 1):
            raise ValueError("outcome must be integer zero or one")
        deployment = row["deployment_sha256"]
        evidence = row["evidence_sha256"]
        if not all(
            isinstance(value, str) and _DIGEST.fullmatch(value)
            for value in (deployment, evidence)
        ):
            raise ValueError("expected lowercase SHA-256 identities")
        if evidence in seen:
            raise ValueError("duplicate evidence across observations")
        seen.add(evidence)
        if row["task"] == task:
            successes, trials = counts.get(deployment, (0, 0))
            counts[deployment] = (successes + outcome, trials + 1)
    return counts


def _means(counts: _Counts) -> dict[str, float]:
    return {
        deployment: (successes + 1) / (trials + 2)
        for deployment, (successes, trials) in sorted(counts.items())
    }


def scores(records: list[dict[str, Any]], task: str) -> dict[str, float]:
    """Return Beta(1, 1) posterior means for deployments observed on this task.

    The two prior pseudo-counts shrink small samples toward one half. Missing
    deployments are omitted. The input list is never modified.
    """
    return _means(_counts(records, task, set()))


def held_out(
    training: list[dict[str, Any]], validation: list[dict[str, Any]], task: str
) -> dict[str, Any]:
    """Measure frozen predictions on disjoint evidence using mean squared error.

    Lower Brier loss is better. Compare the pooled and per-deployment losses
    with the untrained prior's loss of 0.25. Unseen deployments retain that
    prior. Logged outcomes cover only the arm actually tried. Selection bias
    and related examples can distort comparisons even with distinct digests.
    """
    seen: set[str] = set()
    train = _counts(training, task, seen)
    predictions = _means(train)
    test = _counts(validation, task, seen)
    if not test:
        raise ValueError("no held-out observations for the requested task")
    details: dict[str, dict[str, float | int]] = {}
    losses = []
    total = unseen = 0
    for deployment, (successes, trials) in sorted(test.items()):
        prediction = predictions.get(deployment, 0.5)
        if deployment not in predictions:
            unseen += trials
        loss = successes * (1 - prediction) ** 2 + (trials - successes) * prediction**2
        losses.append(loss)
        total += trials
        details[deployment] = {
            "count": trials,
            "prediction": prediction,
            "brier": loss / trials,
        }
    return {
        "task": task,
        "training_count": sum(trials for _, trials in train.values()),
        "validation_count": total,
        "unseen_count": unseen,
        "brier": math.fsum(losses) / total,
        "baseline_brier": 0.25,
        "by_deployment": details,
    }
