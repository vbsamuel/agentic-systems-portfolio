"""Reconcile operator controls with the test inventory and saved suite receipts."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

from tools.verify_suite import INVENTORY, Results, names, reconcile, subjects

GUIDE = Path("docs/WORKFLOWS.md")
EXCEPTIONS = (
    "errors",
    "failures",
    "skipped",
    "expected_failures",
    "unexpected_successes",
)
Row = dict[str, Any]


def mapping(text: str, required: list[str]) -> dict[str, list[str]]:
    """Give every required test one primary workflow, rejecting silent omissions."""
    sections = re.split(r"^## (W[0-9]{2}) ", text, flags=re.M)
    groups: dict[str, list[str]] = {}
    assigned: list[str] = []
    for key, body in zip(sections[1::2], sections[2::2], strict=True):
        lines = re.findall(r"^Control modules are `([a-z0-9_ ]+)`$", body, re.M)
        if key in groups or len(lines) != 1:
            raise ValueError(f"{key}: duplicate workflow or missing module list")
        modules = lines[0].split()
        assigned.extend(modules)
        groups[key] = [test for test in required if test.partition(".")[0] in modules]
    expected = {test.partition(".")[0] for test in required}
    if (
        not groups
        or not all(groups.values())
        or len(assigned) != len(expected)
        or set(assigned) != expected
        or not reconcile(required, required, required)
    ):
        raise ValueError("every inventory module must occur exactly once in the guide")
    return groups


def _unique(pairs: list[tuple[str, Any]]) -> Row:
    if len(pairs) != len(dict(pairs)):
        raise ValueError("ambiguous evidence key")
    return dict(pairs)


def verify(
    folder: Path, required: list[str], revision: str, tree: str, inputs: dict[str, str]
) -> Row:
    """Require matching repository state, plan bytes and exactly one pass per ID."""
    raw = (folder / "plan.json").read_bytes()
    receipt = (folder / "outcomes.json").read_bytes()
    plan = json.loads(raw, object_pairs_hook=_unique)
    result = json.loads(receipt, object_pairs_hook=_unique)
    digest = hashlib.sha256(raw).hexdigest()
    if (
        result["plan_sha256"] != digest
        or plan["revision"] != revision
        or plan["tree"] != tree
        or plan["inputs"] != inputs
        or plan["required"] != required
    ):
        raise ValueError("plan, input, revision or digest mismatch")
    if (
        result["result"] != "suite_passed"
        or result["unchanged"] is not True
        or type(result["executed"]) is not int
        or result["executed"] != len(required)
        or any(result[name] != [] for name in EXCEPTIONS)
        or not isinstance(plan["discovered"], list)
        or not isinstance(result["passed"], list)
        or not reconcile(required, plan["discovered"], result["passed"])
    ):
        raise ValueError("suite incomplete or inconsistent")
    return dict(plan_sha256=digest, outcomes_sha256=hashlib.sha256(receipt).hexdigest())


def focused(ids: list[str]) -> None:
    """Run an isolated selection without accepting skips or expected failures."""
    sys.path.insert(0, str(INVENTORY.parent.resolve()))
    modules = sorted({case.partition(".")[0] for case in ids})
    suite = unittest.defaultTestLoader.loadTestsFromNames(modules)
    found = list(names(suite))
    if not reconcile(ids, found, found):
        raise ValueError("selected tests unavailable")
    result = unittest.TextTestRunner(verbosity=2, resultclass=Results).run(suite)
    if (
        not isinstance(result, Results)
        or not result.wasSuccessful()
        or not reconcile(ids, found, result.passed)
    ):
        raise ValueError("selected controls incomplete")


def main() -> int:
    """Emit a control receipt only. Live outcomes require separate observations."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", metavar="WORKFLOW")
    mode.add_argument("--artifacts", type=Path)
    args = parser.parse_args()
    try:
        required = INVENTORY.read_text().splitlines()
        groups = mapping(GUIDE.read_text(encoding="utf-8"), required)
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip()
        tree = subprocess.check_output(
            ["git", "rev-parse", "HEAD^{tree}"], text=True
        ).strip()
        if subprocess.check_output(["git", "status", "--porcelain"]):
            raise ValueError("use a clean checkout for attributable results")
        before = subjects()
        if args.run is not None:
            groups = {args.run: groups[args.run]}
            with redirect_stdout(sys.stderr):
                focused(groups[args.run])
            evidence: Row = {"source": "focused_execution"}
        else:
            evidence = verify(args.artifacts, required, revision, tree, before)
            evidence["source"] = "suite_receipt"
        if (
            subjects() != before
            or subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            != revision
        ):
            raise ValueError("checkout changed during verification")
        print(
            json.dumps(
                dict(
                    revision=revision,
                    tree=tree,
                    scope="automated_controls_only",
                    **evidence,
                    workflows={
                        k: dict(passed=len(v), test_ids=v) for k, v in groups.items()
                    },
                ),
                indent=2,
            )
        )
        return 0
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        print(json.dumps(dict(status="BLOCKED", reason=str(exc))), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
