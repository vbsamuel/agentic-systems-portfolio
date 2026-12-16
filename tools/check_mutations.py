"""Check that independent tests detect specific changes to authorization predicates."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CASES = {
    "EDIT-01": (
        "repair_agent.py",
        'proposal["old_text"] == proposal["new_text"]',
        'proposal["old_text"] != proposal["new_text"]',
        "test_repair_agent.ProposalContractTests.test_reject_noop",
    ),
    "GRANT-01": (
        "approval_grants.py",
        'message["expires_at"] <=',
        'message["expires_at"] <',
        "test_approval_grants.ApprovalGrantsTests.test_bound_grant_and_expiry",
    ),
}


def exercise(test: str, source: Path) -> subprocess.CompletedProcess[str]:
    """Run one named test with an isolated import path and fresh bytecode."""
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join((str(source), str(Path("tests").resolve()))),
    )
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "-v", test],
        cwd=source,
        env=env,
        timeout=30,
        text=True,
        capture_output=True,
        check=False,
    )


def probe(file: str, old: str, new: str, test: str) -> dict[str, str]:
    """Require a passing baseline and a specific assertion failure after mutation."""
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "src"
        shutil.copytree(
            "src", source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
        target = source / "agentic_portfolio" / file
        content = target.read_text(encoding="utf-8")
        if content.count(old) != 1:
            raise ValueError(f"Review mutation anchor in {file}")
        baseline = exercise(test, source)
        if (
            baseline.returncode
            or not baseline.stderr.strip().endswith("OK")
            or "Ran 1 test " not in baseline.stderr
        ):
            raise RuntimeError(f"Invalid baseline for {test}")
        original = hashlib.sha256(target.read_bytes()).hexdigest()
        target.write_text(content.replace(old, new), encoding="utf-8")
        mutant = exercise(test, source)
        killed = (
            mutant.returncode == 1
            and "AssertionError: ValueError not raised" in mutant.stderr
            and "FAILED (failures=1)" in mutant.stderr
            and "Ran 1 test " in mutant.stderr
        )
        return {
            "test": test,
            "source_sha256": original,
            "mutant_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "diagnostic_sha256": hashlib.sha256(mutant.stderr.encode()).hexdigest(),
            "result": "killed"
            if killed
            else ("survived" if mutant.returncode == 0 else "inconclusive"),
        }


def main() -> int:
    """Retain missing and inconclusive probes in the denominator."""
    results = {}
    for key, case in CASES.items():
        try:
            results[key] = probe(*case)
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            results[key] = {"result": "blocked", "reason": type(error).__name__}
    output = Path("artifacts/mutations.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print({key: item["result"] for key, item in results.items()})
    return (
        0
        if results and all(item["result"] == "killed" for item in results.values())
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
