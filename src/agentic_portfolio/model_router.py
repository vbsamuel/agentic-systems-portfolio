"""Choose one permitted deployment before any prompt leaves the process."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from .learning import held_out, scores
from .repair_replay import SUCCESS, fingerprint, replay

Row = dict[str, Any]
NEEDS = {
    "repair": {"chat", "code", "json"},
    "catalog": {"chat", "catalog", "json"},
    "diagnosis": {"chat", "code"},
}
FIELDS = {"provider", "model", "revision", "url", "protocol", "capabilities"}


def _unique(items: list[tuple[str, Any]]) -> Row:
    if len(dict(items)) != len(items):
        raise ValueError("duplicate key")
    return dict(items)


def _read(path: Path, expected: str | None) -> tuple[Row, str]:
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and expected != digest:
        raise ValueError("digest mismatch")
    obj = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(obj, dict):
        raise ValueError("expected JSON object")
    return obj, digest


def _eligible(policy: Row, task: str) -> dict[str, Row]:
    if (
        set(policy) != {"version", "allowed", "deployments", "training", "validation"}
        or type(policy["version"]) is not int
        or policy["version"] != 1
        or not isinstance(policy["deployments"], dict)
        or not isinstance(policy["allowed"], list)
        or not isinstance(policy["training"], list)
        or not isinstance(policy["validation"], list)
    ):
        raise ValueError("invalid routing policy")
    candidates: dict[str, Row] = {}
    seen: set[str] = set()
    for name in policy["allowed"]:
        if not isinstance(name, str) or not name or name in seen:
            raise ValueError("invalid deployment name")
        seen.add(name)
        item = policy["deployments"].get(name)
        if (
            not isinstance(item, dict)
            or set(item) - {"token_env"} != FIELDS
            or not all(
                isinstance(v, str) and v.strip()
                for k, v in item.items()
                if k != "capabilities"
            )
            or item["protocol"] not in ("openai", "ollama")
            or not isinstance(item["capabilities"], list)
            or not all(isinstance(c, str) for c in item["capabilities"])
        ):
            raise ValueError("invalid approved deployment")
        if NEEDS[task].issubset(item["capabilities"]):
            candidates[name] = item
    if not candidates:
        raise ValueError("no eligible deployment")
    return candidates


def _select(policy: Row, task: str, digest: str) -> Row:
    candidates = _eligible(policy, task)
    ids = {name: fingerprint(item) for name, item in candidates.items()}
    train, test = policy["training"], policy["validation"]
    estimates = scores(train, task)
    validation = scores(test, task)
    metrics = None
    if estimates or validation:
        metrics = held_out(train, test, task)
        if not set(ids.values()) <= estimates.keys() & validation.keys() or any(
            metrics["by_deployment"][key]["brier"] >= 0.25 for key in ids.values()
        ):
            raise ValueError("insufficient evidence or failed calibration gate")
    ranking = {name: estimates.get(key, 0.5) for name, key in ids.items()}
    selected = max(ranking, key=ranking.__getitem__)
    return dict(
        task=task,
        policy_sha256=digest,
        required=sorted(NEEDS[task]),
        eligible=ids,
        scores=ranking,
        validation=metrics,
        selected=selected,
        deployment_sha256=ids[selected],
    )


def route(config: Row, task: str) -> Row:
    """Resolve managed calls without inheriting a caller's URL or credentials."""
    path = os.getenv("MODEL_ROUTER")
    pin = os.getenv("MODEL_ROUTER_SHA256")
    if path is None and pin is None:
        return config
    if not path:
        raise ValueError("MODEL_ROUTER path required")
    policy, digest = _read(Path(path), pin)
    receipt = _select(policy, task, digest)
    if prior := config.get("route"):
        if prior != receipt:
            raise ValueError("routing decision changed during run")
    item = policy["deployments"][receipt["selected"]]
    token = os.getenv(item["token_env"]) if "token_env" in item else ""
    if "token_env" in item and not token:
        raise ValueError("deployment credential missing")
    resolved: Row = {
        key: config[key] for key in ("max_tokens", "system_prompt") if key in config
    }
    return dict(
        resolved,
        url=item["url"],
        model=item["model"],
        protocol=item["protocol"],
        token=token,
        timeout_seconds=180,
        max_response_bytes=100000,
        route=receipt,
    )


def experience(path: Path, digest: str) -> Row:
    """Distill one externally pinned repair journal into a binary routing reward."""
    report, _ = _read(path, digest)
    summary = replay(report)
    if summary["status"] not in (SUCCESS, "FAILED_VERIFICATION"):
        raise ValueError("no verified outcome")
    receipt = report["events"][1].get("route")
    if not receipt or receipt["task"] != "repair":
        raise ValueError("managed repair required")
    if report["events"][1]["model"] != report["events"][2]["model"]:
        raise ValueError("model identity changed")
    row = dict(
        task="repair",
        deployment_sha256=receipt["deployment_sha256"],
        evidence_sha256=summary["integrity"],
        verified=True,
        outcome=int(summary["status"] == SUCCESS),
    )
    scores([row], "repair")
    return row


def update(policy: Row, training: list[list[str]], validation: list[list[str]]) -> Row:
    """Build a new policy from pinned reports, preserving prior observations."""
    candidate = dict(policy)
    for key, batch in (("training", training), ("validation", validation)):
        candidate[key] = policy[key] + [
            experience(Path(path), digest) for path, digest in batch
        ]
    _select(candidate, "repair", fingerprint(candidate))
    return candidate


def main() -> int:
    """Print a routing decision or extract a reward without network activity."""
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=[*NEEDS, "experience", "update"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--sha256", required=True)
    for group in ("training", "validation"):
        parser.add_argument(
            "--" + group,
            action="append",
            nargs=2,
            metavar=("REPORT", "SHA256"),
            default=[],
        )
    args = parser.parse_args()
    if args.action == "experience":
        result = experience(args.path, args.sha256)
    else:
        policy, digest = _read(args.path, args.sha256)
        result = (
            update(policy, args.training, args.validation)
            if args.action == "update"
            else _select(policy, args.action, digest)
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
