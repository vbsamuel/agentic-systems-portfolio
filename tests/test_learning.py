"""Contract tests use generated identities and outcomes, never deployment evidence."""

import hashlib
import unittest
from typing import Any

from agentic_portfolio.learning import held_out, scores


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def observation(
    index: int, deployment: str, result: int, task: str = "repair"
) -> dict[str, Any]:
    return {
        "evidence_sha256": digest(f"observation {index}"),
        "deployment_sha256": digest(deployment),
        "outcome": result,
        "verified": True,
        "task": task,
    }


class LearningTests(unittest.TestCase):
    def test_posterior_conditions_on_task_and_deployment(self) -> None:
        records = [
            observation(1, "a", 1),
            observation(2, "a", 1),
            observation(3, "a", 0),
            observation(4, "b", 0),
            observation(5, "a", 0, "catalog"),
            observation(6, "c", 1, "diagnosis"),
        ]
        expected = {digest("a"): 3 / 5, digest("b"): 1 / 3}
        self.assertEqual(scores(records, "repair"), expected)
        self.assertEqual(scores(records[::-1], "repair"), expected)
        self.assertEqual(scores(records, "catalog"), {digest("a"): 1 / 3})
        self.assertEqual(scores(records, "diagnosis"), {digest("c"): 2 / 3})
        self.assertEqual(scores([], "repair"), {})
        self.assertEqual(scores(records[:1], "catalog"), {})
        self.assertEqual(scores(records[:2], "repair"), {digest("a"): 3 / 4})

    def test_rejects_unverified_ambiguous_or_duplicate_evidence(self) -> None:
        row = observation(1, "a", 1)
        bad_fields: dict[str, list[object]] = {
            "verified": [False, None, 1, "true"],
            "outcome": [True, False, -1, 2, 0.0, "1", None],
            "task": ["repair ", None, "unknown", []],
            "deployment_sha256": ["A" * 64, "", None, "f" * 63, "g" * 64],
            "evidence_sha256": [0, "a" * 65, "A" * 64, "g" * 64],
            "score": [1],
        }
        for key, invalid in bad_fields.items():
            for value in invalid:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    scores([{**row, key: value}], "catalog")
        malformed: list[Any] = [
            [{"verified": True}],
            [None],
            {},
            [row, observation(1, "b", 0, "catalog")],
        ]
        for bad in malformed:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                scores(bad, "repair")
        with self.assertRaises(ValueError):
            scores([], "other")

    def test_held_out_exposes_regression_without_refitting(self) -> None:
        training = [
            observation(1, "a", 1),
            observation(2, "a", 1),
            observation(3, "a", 0, "catalog"),
        ]
        validation = [
            observation(4, "a", 0),
            observation(5, "a", 0),
            observation(6, "b", 1),
            observation(7, "a", 1, "catalog"),
        ]
        result = held_out(training, validation, "repair")
        self.assertEqual(result["training_count"], 2)
        self.assertEqual(result["validation_count"], 3)
        self.assertEqual(result["unseen_count"], 1)
        self.assertEqual(result["baseline_brier"], 0.25)
        self.assertAlmostEqual(result["brier"], (2 * (3 / 4) ** 2 + 0.25) / 3)
        self.assertGreater(result["brier"], result["baseline_brier"])
        self.assertEqual(
            result["by_deployment"][digest("a")],
            {"count": 2, "prediction": 0.75, "brier": 0.5625},
        )
        self.assertEqual(
            result["by_deployment"][digest("b")],
            {"count": 1, "prediction": 0.5, "brier": 0.25},
        )
        self.assertEqual(held_out(training, validation[::-1], "repair"), result)
        improved = held_out(training, [observation(8, "a", 1)], "repair")
        self.assertAlmostEqual(improved["brier"], 1 / 16)
        self.assertEqual(scores(training, "repair"), {digest("a"): 0.75})

    def test_holdout_blocks_leakage_and_missing_support(self) -> None:
        training = [observation(1, "a", 1)]
        for validation in (
            [],
            [observation(2, "a", 0, "diagnosis")],
            [observation(1, "b", 0)],
            [observation(2, "a", 0), observation(2, "b", 1)],
        ):
            with self.subTest(validation=validation), self.assertRaises(ValueError):
                held_out(training, validation, "repair")
