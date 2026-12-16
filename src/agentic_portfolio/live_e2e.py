"""Integrated operational coordinator for actual model-authored repair and HTTP publishing.

No model, service, or tool result is simulated here. Two independent mutation
paths must qualify for overall success. Evidence is written after each stage,
including on failures. Source checkout remains untouched; repaired candidate
is saved as a Git ref. Catalog writeback requires explicit runtime authority.
"""

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .catalog_agent import model_governed_reconcile
from .event_journal import EventJournal
from .http_integration import Endpoint, synchronize
from .repair_agent import execute as execute_repair
from .repair_agent import review, runtime_identity
from .repair_replay import replay
from .trace_spans import stage_scope


def atomic_json(path: str | Path, value: object) -> None:
    """Flush a JSON snapshot to a sibling file before replacing the destination."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    scratch = target.with_name(target.name + ".pending")
    with scratch.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, default=str)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(scratch, target)


def execute(config: dict[str, Any], output: str | Path) -> dict[str, Any]:
    """Journal repair and catalog stages, checking saved candidate refs on resume."""
    run_id = str(uuid.uuid4())

    record: dict[str, Any] = {
        "schema_version": 1,
        "run_id": run_id,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "state": "RUNNING",
        "stages": [],
        "engineering": None,
        "catalog": None,
    }
    prior = None
    if config.get("resume_verified_engineering") and Path(output).exists():
        prior = json.loads(Path(output).read_text(encoding="utf-8"))
        candidate = prior.get("engineering") or {}
        if candidate.get("status") != "VERIFIED_CANDIDATE_PERSISTED":
            raise ValueError(
                "resume refused: previous engineering verification missing"
            )
        repo = config["engineering"]["repository"]

        def rev(*parts: str) -> str:
            return subprocess.run(
                ["git", "-C", repo, *parts],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            ).stdout.strip()

        if (
            rev("rev-parse", "HEAD") != candidate["base_revision"]
            or rev("rev-parse", candidate["candidate_ref"])
            != candidate["candidate_revision"]
            or rev("status", "--porcelain")
        ):
            raise ValueError(
                "resume refused: candidate ref, baseline, or clean source changed"
            )
        record = prior
        record["state"] = "RUNNING"
        record["stages"].append(
            {
                "name": "resume_verified_engineering",
                "state": "REUSED",
                "outcome": candidate["candidate_revision"],
            }
        )
    journal = EventJournal(str(Path(output).with_suffix(".events.sqlite3")))
    last = journal.read(record["run_id"])
    if prior:
        receipt = replay(candidate)
        anchors = [
            event["payload"].get("repair_integrity")
            for event in last
            if event["kind"] == "engineering_outcome"
        ]
        bound = config["engineering"]
        if (
            receipt["runtime"] != runtime_identity()
            or not anchors
            or set(anchors) != {receipt["integrity"]}
            or candidate["repository"] != str(Path(bound["repository"]).resolve())
            or candidate["allowed_files"] != sorted(set(bound["allowed_files"]))
            or candidate["command"] != bound["validation_command"]
            or candidate["timeout_seconds"] != int(bound["timeout_seconds"])
        ):
            raise ValueError(
                "resume refused: original review or execution policy changed"
            )
    parent = last[-1]["event_id"] if last else None

    def emit(kind: str, payload: dict[str, Any]) -> str:
        nonlocal parent
        entry = journal.append(record["run_id"], kind, payload, parent_id=parent)
        parent = entry["event_id"]
        return parent

    emit("execution_started", {"state": record["state"], "resuming": bool(prior)})
    atomic_json(output, record)

    def step(name: str, action: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        beginning = time.perf_counter_ns()
        stage_parent = emit("stage_started", {"name": name})
        print(
            json.dumps(
                {"phase": "STAGE_STARTED", "stage": name, "run_id": record["run_id"]}
            ),
            flush=True,
        )
        try:
            with stage_scope(journal, record["run_id"], stage_parent):
                result = action()
            stage: dict[str, Any] = {
                "name": name,
                "state": "COMPLETED",
                "elapsed_ms": round((time.perf_counter_ns() - beginning) / 1e6, 3),
            }
            if isinstance(result, dict):
                stage["outcome"] = result.get("status", result.get("verified"))
            record["stages"].append(stage)
            emit("stage_completed", stage)
            print(
                json.dumps(
                    {
                        "phase": "STAGE_COMPLETED",
                        "stage": name,
                        "elapsed_ms": stage["elapsed_ms"],
                    }
                ),
                flush=True,
            )
            atomic_json(output, record)
            return result
        except Exception as error:
            record["stages"].append(
                {
                    "name": name,
                    "state": "FAILED",
                    "error": type(error).__name__ + ": " + str(error),
                    "elapsed_ms": round((time.perf_counter_ns() - beginning) / 1e6, 3),
                }
            )
            record["state"] = "FAILED"
            emit("stage_failed", record["stages"][-1])
            print(
                json.dumps(
                    {
                        "phase": "STAGE_FAILED",
                        "stage": name,
                        "error": record["stages"][-1]["error"],
                    }
                ),
                flush=True,
            )
            atomic_json(output, record)
            raise

    policy = config["approvals"]
    if not isinstance(
        policy.get("engineering_worktree_mutation"), bool
    ) or not isinstance(policy.get("catalog_writeback"), bool):
        raise ValueError("both explicit approval booleans required")
    # Do not advance if an earlier candidate fails or requires review.
    engineering = (
        record["engineering"]
        if prior
        else step(
            "engineering_real_model_to_git_repair",
            lambda: execute_repair(
                config,
                approve=review if policy["engineering_worktree_mutation"] else None,
            ),
        )
    )
    record["engineering"] = engineering
    emit(
        "engineering_outcome",
        {
            "status": engineering.get("status"),
            "repair_integrity": engineering.get("integrity"),
            "candidate_revision": engineering.get("candidate_revision"),
        },
    )
    atomic_json(output, record)
    if engineering["status"] != "VERIFIED_CANDIDATE_PERSISTED":
        record["state"] = "BLOCKED_ENGINEERING"
        atomic_json(output, record)
        return record

    catalog = config["catalog"]
    model_catalog = config.get("catalog_model_driven", False)
    if model_catalog:
        catalog_result = step(
            "catalog_real_model_decision_and_conditional_publication",
            lambda: model_governed_reconcile(
                config.get("catalog_model_endpoint", config["model_endpoint"]),
                Endpoint(**catalog["authoritative"]),
                Endpoint(**catalog["published"]),
                writeback=policy["catalog_writeback"],
                approved_digest=config.get("catalog_approved_digest"),
                authority_policy=config.get("catalog_authority_policy"),
                approval_grant=(
                    json.loads(Path(config["catalog_approval_grant_file"]).read_text())
                    if config.get("catalog_approval_grant_file")
                    else config.get("catalog_approval_grant")
                ),
                approval_key=os.environ.get("AGENTIC_APPROVAL_SIGNING_KEY"),
                approval_allowed_signers=config.get("approval_allowed_signers_file"),
                run_id=record["run_id"],
                effect_ledger_path=str(Path(output).with_suffix(".effects.sqlite3")),
                frozen_proposal=(
                    prior.get("catalog")
                    if prior and config.get("catalog_approved_digest")
                    else None
                ),
            ),
        )
    else:
        if policy["catalog_writeback"]:
            raise ValueError("publication requires signed model-governed review")
        catalog_result = step(
            "catalog_live_http_reconcile_and_verify",
            lambda: synchronize(
                Endpoint(**catalog["authoritative"]),
                Endpoint(**catalog["published"]),
                writeback=False,
            ),
        )
    record["catalog"] = catalog_result
    emit(
        "catalog_outcome",
        {
            "status": catalog_result.get("status"),
            "verified": catalog_result.get("verified"),
            "writeback_performed": catalog_result.get("writeback_performed", False),
            "decision_digest": catalog_result.get("decision_digest"),
        },
    )
    catalog_ok = catalog_result["verified"] and (
        (catalog_result.get("before", {}).get("status") == "PASS" and not model_catalog)
        or catalog_result.get("writeback_performed", False)
        or catalog_result.get("effect_recovered", False)
    )
    record["state"] = "PASS" if catalog_ok else "BLOCKED_CATALOG"
    record["finished_at"] = datetime.now(timezone.utc).isoformat()
    emit("execution_finalized", {"state": record["state"]})
    record["event_journal"] = journal.path
    atomic_json(output, record)
    return record


def main(argv: list[str] | None = None) -> int:
    """Execute the requested run and preserve partial evidence on failure."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
        result = execute(cfg, args.output)
    except Exception as exc:
        destination = Path(args.output)
        if destination.exists():
            try:
                artifact = json.loads(destination.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                artifact = {}
        else:
            artifact = {}
        artifact.update(state="FAILED", error=type(exc).__name__ + ": " + str(exc))
        atomic_json(destination, artifact)
        result = artifact
    print(
        json.dumps(
            {
                "state": result["state"],
                "report": args.output,
                "run_id": result.get("run_id"),
            }
        )
    )
    return 0 if result["state"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
