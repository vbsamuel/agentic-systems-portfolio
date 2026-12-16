"""Challenge the workflow map and forged or incomplete execution receipts."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.verify_workflows import EXCEPTIONS, GUIDE, INVENTORY, mapping, verify


class WorkflowChecks(unittest.TestCase):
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
            for patch in (
                dict(passed=ids[:1] * 2),
                dict(passed=ids[:1]),
                dict(executed=1),
                dict(unchanged=1),
                dict(result="blocked"),
                dict(plan_sha256="other"),
                *[{name: [ids[0]]} for name in EXCEPTIONS],
            ):
                receipt.write_text(json.dumps(result | patch))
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
