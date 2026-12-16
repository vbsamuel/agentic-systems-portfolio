"""Challenge the workflow map and forged or incomplete execution receipts."""

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import verify_workflows
from tools.verify_workflows import EXCEPTIONS, GUIDE, INVENTORY, mapping, verify


class WorkflowChecks(unittest.TestCase):
    def test_focused_json_isolated_from_progress(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            redirect_stdout(stdout),
            redirect_stderr(stderr),
            patch.object(sys, "argv", ["workflow", "--run", "W04"]),
            patch.object(
                verify_workflows,
                "focused",
                side_effect=lambda ids: print("running", ids[0]),
            ),
            patch.object(verify_workflows, "subjects", return_value={}),
            patch.object(
                verify_workflows.subprocess,
                "check_output",
                side_effect=["commit", "tree", b"", "commit"],
            ),
        ):
            self.assertEqual(verify_workflows.main(), 0)
        self.assertIn("running", stderr.getvalue())
        self.assertEqual(list(json.loads(stdout.getvalue())["workflows"]), ["W04"])

    def test_complete_partition(self):
        required = INVENTORY.read_text().splitlines()
        text = GUIDE.read_text(encoding="utf-8")
        groups = mapping(text, required)
        self.assertEqual(sorted(groups), [f"W{i:02}" for i in range(1, 15)])
        self.assertCountEqual(
            required, [test for group in groups.values() for test in group]
        )
        for changed in (
            text.replace("test_candidate_lineage", "test_unknown"),
            text.replace("## W02 ", "## W01 "),
            text.replace("test_replay ", "test_replay test_replay "),
            text.replace("Control modules are", "Unknown"),
        ):
            with self.assertRaises(ValueError):
                mapping(changed, required)

    def test_receipt_rejects_drift(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ids = ["test_a.Tests.one", "test_b.Tests.two"]
            inputs = {"src/a.py": "digest"}
            plan = dict(
                revision="one", tree="tree", inputs=inputs, required=ids, discovered=ids
            )
            raw = json.dumps(plan).encode()
            (root / "plan.json").write_bytes(raw)
            result = dict(
                result="suite_passed",
                unchanged=True,
                executed=2,
                passed=ids,
                plan_sha256=hashlib.sha256(raw).hexdigest(),
                **dict.fromkeys(EXCEPTIONS, []),
            )
            receipt = root / "outcomes.json"
            receipt.write_text(json.dumps(result))
            args = (root, ids, "one", "tree", inputs)
            self.assertEqual(verify(*args)["plan_sha256"], result["plan_sha256"])
            for override in (
                dict(passed=ids[:1] * 2),
                dict(passed=ids[:1]),
                dict(executed=1),
                dict(unchanged=1),
                dict(result="blocked"),
                dict(plan_sha256="other"),
                *[{name: [ids[0]]} for name in EXCEPTIONS],
            ):
                receipt.write_text(json.dumps(result | override))
                with self.assertRaises(ValueError):
                    verify(*args)
            receipt.write_text(json.dumps(result))
            for change in (
                dict(revision="other"),
                dict(tree="other"),
                dict(discovered=ids[:1]),
                dict(inputs={}),
                dict(required=ids[:1]),
            ):
                changed = json.dumps(plan | change).encode()
                (root / "plan.json").write_bytes(changed)
                receipt.write_text(
                    json.dumps(
                        result | dict(plan_sha256=hashlib.sha256(changed).hexdigest())
                    )
                )
                with self.assertRaises(ValueError):
                    verify(*args)
            receipt.write_text('{"passed":[],"passed":[]}')
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                verify(*args)
