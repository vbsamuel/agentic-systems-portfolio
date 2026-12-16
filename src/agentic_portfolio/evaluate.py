"""Run synthetic defects against a real endpoint and recompute local observations."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .repair_agent import execute, git, review

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evidence" / "repair-cases"
SUCCESS = "VERIFIED_CANDIDATE_PERSISTED"
Row = dict[str, Any]


def prepare(case: Row, repo: Path) -> Row:
    """Create an isolated fixture with a red assertion and a green control."""
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "subject.py").write_text(case["source"], encoding="utf-8")
    validator = f"""import ast
import json
from pathlib import Path
tree=ast.parse(Path("subject.py").read_text(encoding="utf-8"))
allowed=(ast.Module,ast.FunctionDef,ast.arguments,ast.arg,ast.Return,ast.BinOp,ast.UnaryOp,ast.USub,ast.Mult,ast.Pow,ast.Add,ast.Sub,ast.Name,ast.Load,ast.Constant,ast.Compare,ast.Gt,ast.GtE)
if len(tree.body)!=1 or any(type(node) not in allowed for node in ast.walk(tree)):
    raise ValueError("Expected a pure arithmetic function")

from subject import calculate
checks = {dict(control=case["control"], defect=case["defect"])!r}
results = {{}}
for name,(value,expected) in checks.items():
    actual=calculate(value)
    results[name]=type(actual) is type(expected) and actual==expected
    if not results[name]:
        print(name, value, 'expected', expected, 'got', actual)
print(json.dumps(results))
raise SystemExit(0 if all(results.values()) else 1)
"""
    (repo / "verify.py").write_text(validator, encoding="utf-8")
    git(repo, "add", "subject.py", "verify.py")
    git(
        repo,
        "-c",
        "user.name=Evaluation",
        "-c",
        "user.email=eval@example.invalid",
        "commit",
        "-qm",
        "Synthetic defect",
    )
    return dict(
        repository=str(repo),
        allowed_files=["subject.py"],
        validation_command=[sys.executable, "verify.py"],
        timeout_seconds=15,
        commit_identity=dict(name="Evaluation", email="eval@example.invalid"),
    )


def run(directory: Path) -> None:
    """Preserve raw reports, including rejected or failed attempts."""
    from .demo import endpoint

    model = endpoint()
    revision = git(ROOT, "rev-parse", "HEAD")
    if git(ROOT, "status", "--porcelain"):
        raise ValueError("use a clean committed portfolio checkout")
    directory.mkdir(parents=True, exist_ok=False)
    for path in sorted(CASES.glob("*.json")):
        spec = prepare(json.loads(path.read_bytes()), directory / path.stem)
        report: Row = {}
        start = time.monotonic()
        try:
            execute(
                dict(engineering=spec, model_endpoint=model),
                approve=review,
                report=report,
            )
        except (
            subprocess.SubprocessError,
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            IndexError,
        ) as exc:
            report.update(status="FAILED", error=type(exc).__name__)
        record = dict(
            case=path.stem,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            revision=revision,
            model=model["model"],
            elapsed=time.monotonic() - start,
            report=report,
        )
        (directory / path.name).write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )


def observations(result: Row) -> Row:
    """Require a complete assertion record and matching process outcome."""
    values = json.loads(result["stdout"].splitlines()[-1])
    if (
        set(values) != {"control", "defect"}
        or any(type(v) is not bool for v in values.values())
        or result["exit_code"] != int(not all(values.values()))
    ):
        raise ValueError("invalid assertion evidence")
    return dict(values)


def metrics(directory: Path) -> Row:
    """Recompute rates from raw reports without silently dropping failures."""
    paths = sorted(CASES.glob("*.json"))
    if not paths or {p.name for p in paths} != {
        p.name for p in directory.glob("*.json")
    }:
        raise ValueError("incomplete case set")
    versions: set[tuple[str, str]] = set()
    successes = regressions = validated = 0
    elapsed = 0.0
    tokens = []
    negative = None
    for path in paths:
        row = json.loads((directory / path.name).read_bytes())
        if (
            row["case"] != path.stem
            or row["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest()
        ):
            raise ValueError("case drift")
        versions.add((row["revision"], row["model"]))
        elapsed += row["elapsed"]
        report = row["report"]
        events = {event["stage"]: event for event in report["events"]}
        if observations(events["baseline_reproduction"]["result"]) != {
            "control": True,
            "defect": False,
        }:
            raise ValueError("invalid baseline")
        tokens.append(
            (events.get("model_proposal", {}).get("usage") or {}).get("total_tokens")
        )
        success = report["status"] == SUCCESS
        checked: Row = {}
        if "independent_test_execution" in events:
            checked = observations(events["independent_test_execution"]["result"])
            validated += 1
            regressions += int(not checked["control"])
        if success:
            if (
                "independent_test_execution" not in events
                or not all(checked.values())
                or not report["approved_digest"]
                or report["approved_digest"] != report["proposal_digest"]
                or events["persistent_candidate"]["ref"] != report["candidate_ref"]
                or git(directory / path.stem, "rev-parse", report["candidate_ref"])
                != report["candidate_revision"]
            ):
                raise ValueError("unsubstantiated success")
        if path.stem == "conflict":
            if success:
                raise ValueError("contradictory case passed")
            negative = report["status"]
        else:
            successes += int(success)
    if len(versions) != 1 or negative is None:
        raise ValueError("mixed versions or missing negative control")
    revision, model = versions.pop()
    return dict(
        revision=revision,
        model=model,
        attempts=len(paths),
        success_rate=successes / (len(paths) - 1),
        negative_status=negative,
        validated=validated,
        regression_rate=regressions / validated if validated else None,
        elapsed_seconds=elapsed,
        total_tokens=sum(tokens) if all(type(t) is int for t in tokens) else None,
        cost=None,
    )


def main() -> int:
    """Run once or independently recompute a saved directory."""
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run", "metrics"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        run(args.directory)
    result = metrics(args.directory)
    print(json.dumps(result, indent=2))
    return (
        0
        if result["negative_status"] == "FAILED_VERIFICATION"
        and result["success_rate"] == 1
        and result["validated"] == result["attempts"]
        and result["regression_rate"] == 0
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
