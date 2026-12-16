"""Reconcile discovered tests and terminal outcomes with the reviewed inventory."""

import hashlib
import json
import platform
import subprocess
import sys
import unittest
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

INVENTORY = Path("tests/required.txt")


def digest(path: Path) -> str:
    """Identify the exact bytes used by the runner."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def subjects() -> dict[str, str]:
    """Include code, fixtures, policy and tests in the change boundary."""
    names = (
        subprocess.check_output(
            [
                "git",
                "ls-files",
                "-z",
                "src",
                "tests",
                "tools",
                "contracts",
                "docs/WORKFLOWS.md",
                "config",
                "evidence/repair-cases",
                "pyproject.toml",
                "CODING_STANDARD.md",
                ".github/workflows/verify.yml",
            ]
        )
        .decode()
        .split("\0")
    )
    return {name: digest(Path(name)) for name in names if name}


def names(suite: unittest.TestSuite) -> Iterator[str]:
    """Flatten discovery without discarding duplicates or import failures."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from names(item)
        else:
            yield item.id()


class Results(unittest.TextTestResult):
    """Count a test only after its terminal outcome is observed."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Track successful and unsuccessful executions independently."""
        super().__init__(*args, **kwargs)
        self.passed: list[str] = []

    def addSuccess(self, test: unittest.TestCase) -> None:
        """Record the ID reported by the running test."""
        self.passed.append(test.id())
        super().addSuccess(test)


def reconcile(required: list[str], found: list[str], passed: list[str]) -> bool:
    """Require each reviewed ID exactly once at every stage."""
    return (
        bool(required)
        and len(set(required)) == len(required)
        and Counter(required) == Counter(found) == Counter(passed)
    )


def main() -> int:
    """Save the plan before execution and reject omissions, skips and drift."""
    before = subjects()
    suite = unittest.defaultTestLoader.discover("tests")
    found = sorted(names(suite))
    if sys.argv[1:] == ["--list"]:
        print(*found, sep="\n")
        return 0
    required = INVENTORY.read_text(encoding="utf-8").splitlines()
    folder = Path("artifacts")
    folder.mkdir(exist_ok=True)
    plan = {
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "tree": subprocess.check_output(
            ["git", "rev-parse", "HEAD^{tree}"], text=True
        ).strip(),
        "runtime": platform.python_version(),
        "platform": sys.platform,
        "runner_sha256": digest(Path(sys.executable)),
        "inputs": before,
        "required": required,
        "discovered": found,
    }
    manifest = folder / "plan.json"
    manifest.write_text(json.dumps(plan, sort_keys=True, indent=2), encoding="utf-8")
    identity = digest(manifest)
    if not reconcile(required, found, found):
        print(
            "Review the inventory difference",
            Counter(found) - Counter(required),
            Counter(required) - Counter(found),
            file=sys.stderr,
        )
        return 1
    result = unittest.TextTestRunner(verbosity=2, resultclass=Results).run(suite)
    assert isinstance(result, Results)
    errors = [test.id() for test, _ in result.errors]
    failures = [test.id() for test, _ in result.failures]
    skipped = [test.id() for test, _ in result.skipped]
    unchanged = before == subjects() and identity == digest(manifest)
    accepted = (
        unchanged
        and result.wasSuccessful()
        and result.testsRun == len(required)
        and reconcile(required, found, result.passed)
    )
    receipt = {
        "plan_sha256": identity,
        "executed": result.testsRun,
        "passed": result.passed,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "expected_failures": [test.id() for test, _ in result.expectedFailures],
        "unexpected_successes": [test.id() for test in result.unexpectedSuccesses],
        "unchanged": unchanged,
        "result": "suite_passed" if accepted else "blocked",
    }
    (folder / "outcomes.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
