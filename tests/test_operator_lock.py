import tempfile
import unittest
from pathlib import Path

from agentic_portfolio.vertical import operator_lock, run


class OperatorLockTests(unittest.TestCase):
    def test_second_operator_cannot_enter_same_vertical(self):
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "run.json"
            lock = report.with_suffix(".operator.lock")
            with operator_lock(lock):
                with self.assertRaisesRegex(RuntimeError, "holds this run lock"):
                    run({}, str(report))
            with operator_lock(lock):
                self.assertTrue(lock.exists())


if __name__ == "__main__":
    unittest.main()
