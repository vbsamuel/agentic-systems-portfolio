"""Check replay measurement math and fail-closed report handling."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import benchmark_replay as benchmark


class BenchmarkTests(unittest.TestCase):
    def test_nearest_rank_and_median(self) -> None:
        samples = list(range(20, 0, -1))
        self.assertEqual(
            benchmark.summarize(samples),
            {"min": 1, "median": 10.5, "p95": 19, "max": 20},
        )
        self.assertEqual(samples[0], 20)
        self.assertEqual(benchmark.summarize([0])["p95"], 0)
        with self.assertRaises(ValueError):
            benchmark.summarize([])

    def test_report_digest_is_checked_before_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "run.json"
            path.write_bytes(b"not JSON")
            with self.assertRaisesRegex(ValueError, "digest"):
                benchmark.load_report(path, "0" * 64)
            for raw in (b"[]", b'{"events":[],"events":[]}', b'{"count":NaN}'):
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    benchmark.load_report(path, hashlib.sha256(raw).hexdigest())
            with (
                patch.object(benchmark, "MAX_BYTES", 2),
                self.assertRaisesRegex(ValueError, "limit"),
            ):
                benchmark.load_report(path, hashlib.sha256(raw).hexdigest())

    def test_inconsistent_output_or_changed_input_blocks_receipt(self) -> None:
        def changing(report: dict[str, object]) -> dict[str, object]:
            report["changed"] = True
            return {}

        with self.assertRaisesRegex(ValueError, "input"):
            benchmark.measure({}, 1, changing)
        answers = iter([{"id": 1}, {"id": 2}])
        with self.assertRaisesRegex(ValueError, "output"):
            benchmark.measure({}, 1, lambda report: next(answers))
        for count in (0, benchmark.MAX_ITERATIONS + 1):
            with self.assertRaises(ValueError):
                benchmark.measure({}, count, changing)

    def test_separate_timing_and_allocation_samples(self) -> None:
        # Identity serialization isolates the sampler from model or repair outcomes.
        record = {"private": "sensitive fixture text"}
        result = benchmark.measure(record, 3, lambda report: report.copy())
        self.assertNotIn(record["private"], json.dumps(result))
        self.assertEqual(
            result["output_sha256"],
            hashlib.sha256(b'{"private":"sensitive fixture text"}').hexdigest(),
        )
        for unit in ("wall_ns", "cpu_ns", "peak_python_bytes"):
            values = result["samples"][unit]
            self.assertEqual(len(values), 3)
            self.assertTrue(all(v >= 0 for v in values))
            self.assertEqual(benchmark.summarize(values), result["summary"][unit])
