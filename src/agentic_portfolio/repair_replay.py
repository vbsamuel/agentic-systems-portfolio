"""Reconstruct repair decisions without calling a model, executing code or writing Git."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

Record = dict[str, Any]
VERSION = "repair/v1"
STAGES = (
    "baseline_reproduction",
    "model_request",
    "model_proposal",
    "approval",
    "actual_mutation",
    "independent_test_execution",
    "persistence_intent",
    "persistent_candidate",
)
SUCCESS = "VERIFIED_CANDIDATE_PERSISTED"


def fingerprint(value: object) -> str:
    """Hash canonical JSON, rejecting non-finite numbers."""
    raw = json.dumps(
        value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def approval_digest(report: Record) -> str:
    """Bind reviewed inputs to this run, baseline and exact proposal."""
    return fingerprint(
        {
            key: report[key]
            for key in (
                "schema",
                "runtime",
                "run_id",
                "repository",
                "base_revision",
                "allowed_files",
                "command",
                "timeout_seconds",
                "proposal",
                "input_head",
            )
        }
    )


def _require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _oid(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", value))


def _count(value: int) -> int:
    _require(type(value) is int and value >= 0, "invalid resource counter")
    return value


def _check_flow(report: Record, events: list[Record]) -> str:
    size = len(events)
    failed = report["status"] == "FAILED"
    if size:
        baseline = events[0]["result"]
        _require(
            _oid(report["base_revision"])
            and baseline["command"] == report["command"]
            and type(baseline["exit_code"]) is int
            and (size == 1 or baseline["exit_code"] != 0),
            "invalid baseline",
        )
    if size >= 2:
        request = events[1]
        _require(
            type(report["timeout_seconds"]) is int
            and report["timeout_seconds"] > 0
            and isinstance(report["command"], list)
            and report["command"]
            and all(isinstance(arg, str) for arg in report["command"])
            and report["allowed_files"] == sorted(request["source_sha256"])
            and _count(request["prompt_bytes"]) > 0,
            "invalid request lineage",
        )
    if size >= 3:
        proposal = events[2]["proposal"]
        _require(
            report["input_head"] == events[1]["hash"]
            and proposal == report["proposal"]
            and events[2]["proposal_digest"]
            == report["proposal_digest"]
            == approval_digest(report),
            "proposal binding mismatch",
        )
        if not failed or size > 3:
            path = proposal["path"]
            _require(
                path in report["allowed_files"]
                and not path.startswith("/")
                and ".." not in path.split("/")
                and proposal["old_text"]
                and proposal["old_text"] != proposal["new_text"],
                "invalid edit scope",
            )
    _require(size < 4 or type(events[3]["accepted"]) is bool, "malformed decision")
    accepted = size >= 4 and events[3]["accepted"] is True
    _require(
        report["approved_digest"] == (report["proposal_digest"] if accepted else None)
        and (size < 5 or accepted),
        "invalid approval",
    )
    if size >= 5:
        edit = events[4]
        _require(
            edit["changed_files"] == [report["proposal"]["path"]]
            and edit["diff"]
            and _oid(edit["tree"])
            and report["mutation_performed"] is True,
            "mutation scope mismatch",
        )
    if size >= 6:
        check = events[5]["result"]
        _require(
            check["command"] == report["command"]
            and type(check["exit_code"]) is int
            and (size == 6 or check["exit_code"] == 0),
            "invalid validation",
        )
    if size >= 7:
        intent = events[6]
        revision = intent["candidate_revision"]
        _require(
            _oid(revision)
            and revision != report["base_revision"]
            and intent["tree"] == events[4]["tree"]
            and intent["ref"] == "refs/agentic-repairs/" + revision,
            "invalid persistence intent",
        )
    if failed:
        _require(
            report.get("error") and not report.get("candidate_ref"), "ambiguous failure"
        )
        return "execution error after " + (
            events[-1]["stage"] if events else "admission"
        )
    _require(
        "error" not in report and report["mutation_performed"] is (size >= 5),
        "contradictory result",
    )
    if size == 8:
        _require(
            events[7]["candidate_revision"] == report["candidate_revision"] == revision
            and events[7]["ref"] == report["candidate_ref"] == intent["ref"]
            and report["status"] == SUCCESS
            and report["source_repository_unchanged"] is True,
            "ref readback mismatch",
        )
        return "baseline failed, reviewed edit passed validation and ref was read back"
    _require(
        "candidate_revision" not in report and "candidate_ref" not in report,
        "premature candidate",
    )
    if size == 3 and report["status"] == "AWAITING_APPROVAL":
        return "no reviewer decision"
    if size == 4 and not accepted and report["status"] == "DECLINED":
        return "review declined"
    if (
        size == 6
        and check["exit_code"] != 0
        and report["status"] == "FAILED_VERIFICATION"
    ):
        return "candidate failed validation"
    raise ValueError("illegal terminal state")


def replay(report: Record) -> Record:
    """Verify report structure and lineage. Protect the file digest separately."""
    try:
        body = dict(report)
        seal = body.pop("integrity")
        _require(
            body["schema"] == VERSION and fingerprint(body) == seal,
            "report integrity mismatch",
        )
        events = body["events"]
        _require(
            isinstance(events, list) and len(events) <= len(STAGES),
            "invalid event count",
        )
        parent = body["run_id"]
        _require(re.fullmatch("[a-f0-9]{32}", parent), "invalid run identity")
        elapsed = cpu = 0
        for index, event in enumerate(events):
            data = dict(event)
            current = data.pop("hash")
            _require(
                data["stage"] == STAGES[index]
                and data["previous"] == parent
                and data["sequence"] == index
                and current == fingerprint(data),
                "invalid event lineage",
            )
            elapsed += _count(data["elapsed_ns"])
            cpu += _count(data["process_cpu_ns"])
            parent = current
        reason = _check_flow(body, events)
        resources = body["resources"]
        _require(
            _count(resources["elapsed_ns"]) >= elapsed
            and _count(resources["process_cpu_ns"]) >= cpu,
            "resource totals below observed intervals",
        )
        usage = events[2]["usage"] if len(events) >= 3 else None
        tokens = (usage or {}).get("total_tokens")
        return {
            "schema": VERSION,
            "run_id": body["run_id"],
            "runtime": dict(body["runtime"]),
            "status": body["status"],
            "reason": reason,
            "stages": [e["stage"] for e in events],
            "head": parent,
            "integrity": seal,
            "validation_results": sum(
                e["stage"] in (STAGES[0], STAGES[5]) for e in events
            ),
            "model_request_intents": int(len(events) >= 2),
            "prompt_bytes": events[1]["prompt_bytes"] if len(events) >= 2 else None,
            "response_bytes": _count(events[2]["response_bytes"])
            if len(events) >= 3
            else None,
            "total_tokens": _count(tokens) if tokens is not None else None,
            "cost": None,
            "resources": dict(resources),
            "candidate_revision": body.get("candidate_revision"),
        }
    except (AttributeError, KeyError, IndexError, TypeError) as exc:
        raise ValueError("malformed repair evidence") from exc


def _unique(pairs: list[tuple[str, Any]]) -> Record:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("ambiguous JSON key")
    return dict(pairs)


def main() -> int:
    """Check a trusted external SHA-256 before rendering a private report summary."""
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()
    try:
        raw = args.report.read_bytes()
        _require(hashlib.sha256(raw).hexdigest() == args.sha256, "file digest mismatch")
        record = json.loads(raw, object_pairs_hook=_unique)
        result = replay(record)
        if args.journal:
            lines = [
                json.loads(line, object_pairs_hook=_unique)
                for line in args.journal.read_bytes().splitlines()
            ]
            expected = record["events"] + [
                {"terminal": record["status"], "sha256": args.sha256}
            ]
            _require(
                fingerprint(lines) == fingerprint(expected),
                "journal does not match report",
            )
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "INVALID_EVIDENCE", "error": str(exc)}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
