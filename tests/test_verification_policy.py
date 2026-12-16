"""Falsify denominator checks independently of application behavior."""

import io
import unittest

from tools.verify_suite import Results, reconcile


class VerificationPolicyTests(unittest.TestCase):
    def test_absent_duplicate_substituted_or_unexecuted_cases_block(self):
        required = ["first", "second"]
        self.assertTrue(reconcile(required, required, list(reversed(required))))
        self.assertFalse(reconcile([], [], []))
        for changed in (
            ["first"],
            ["first", "first"],
            ["first", "other"],
            required + ["extra"],
        ):
            with self.subTest(changed=changed):
                self.assertFalse(reconcile(required, changed, required))
                self.assertFalse(reconcile(required, required, changed))
        self.assertFalse(reconcile(["x", "x"], ["x", "x"], ["x", "x"]))

    def test_skip_is_not_an_execution_receipt(self):
        def unavailable():
            raise unittest.SkipTest("missing prerequisite")

        test = unittest.FunctionTestCase(unavailable)
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=Results).run(
            test
        )
        self.assertEqual(len(result.skipped), 1)
        self.assertFalse(reconcile([test.id()], [test.id()], result.passed))
