"""Check a pinned repair report against the live Git repository without checkout.

Obtain the report SHA-256 independently. This checks lineage and edit scope,
not model provenance or safety. Only use a locally trusted Git repository.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, BinaryIO

from agentic_portfolio.repair_replay import replay


def _bounded(stream: BinaryIO) -> bytes:
    limit = 16 * 1024 * 1024
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("report or Git response exceeds 16 MiB")
    return data


def _git(repo: Path, *args: str) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    with tempfile.TemporaryFile() as stream:
        subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "--no-replace-objects",
                "--literal-pathspecs",
                "-c",
                "core.fsmonitor=false",
                "-C",
                str(repo),
                *args,
            ],
            env=env,
            check=True,
            stdout=stream,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        stream.seek(0)
        return _bounded(stream)


def _object(repo: Path, kind: str, oid: str) -> bytes:
    if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", oid):
        raise ValueError("expected a full Git object ID")
    raw = _git(repo, "cat-file", kind, oid)
    header = f"{kind} {len(raw)}\0".encode()
    digest = hashlib.new("sha1" if len(oid) == 40 else "sha256", header + raw)
    if digest.hexdigest() != oid:
        raise ValueError("object identity mismatch")
    return raw


def _file(repo: Path, revision: str, path: str) -> tuple[bytes, bytes]:
    entry = _git(repo, "ls-tree", "-z", revision, "--", path)
    metadata, _, name = entry.partition(b"\t")
    if name != path.encode() + b"\0":
        raise ValueError("path absent from tree")
    mode, kind, oid = metadata.split()
    if mode not in (b"100644", b"100755") or kind != b"blob":
        raise ValueError("regular file required")
    return mode, _object(repo, "blob", oid.decode("ascii"))


def _snapshot(repo: Path, base: str, ref: str, candidate: str) -> None:
    if _git(repo, "rev-parse", "HEAD").strip() != base.encode():
        raise ValueError("base revision drift")
    if _git(repo, "show-ref", "--verify", "--hash", ref).strip() != candidate.encode():
        raise ValueError("candidate ref drift")
    if _git(repo, "status", "--porcelain", "-uall"):
        raise ValueError("source repository is dirty")


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate report key")
    return dict(pairs)


def verify(report: Path, sha256: str, repository: Path) -> dict[str, str]:
    """Verify report bytes, replay the run and reconstruct the approved Git edit."""
    with report.open("rb") as stream:
        data = _bounded(stream)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError("report SHA-256 mismatch")
    record = json.loads(data, object_pairs_hook=_unique)
    if (
        not isinstance(record, dict)
        or record.get("status") != "VERIFIED_CANDIDATE_PERSISTED"
    ):
        raise ValueError("persisted candidate required")
    replay(record)
    repo = repository.resolve(strict=True)
    if (
        record["repository"] != str(repo)
        or _git(repo, "rev-parse", "--show-prefix") != b"\n"
    ):
        raise ValueError("repository root mismatch")
    base = record["base_revision"]
    candidate = record["candidate_revision"]
    ref = record["candidate_ref"]
    if ref != "refs/agentic-repairs/" + candidate:
        raise ValueError("candidate ref mismatch")
    _object(repo, "commit", base)
    commit = _object(repo, "commit", candidate)
    _snapshot(repo, base, ref, candidate)
    mutation = next(
        event for event in record["events"] if event["stage"] == "actual_mutation"
    )
    headers = commit.partition(b"\n\n")[0].splitlines()
    if [line for line in headers if line.startswith(b"parent ")] != [
        b"parent " + base.encode()
    ]:
        raise ValueError("candidate must have only the recorded base as parent")
    tree = mutation["tree"]
    if headers[0] != b"tree " + tree.encode():
        raise ValueError("candidate tree mismatch")
    _object(repo, "tree", tree)
    proposal = record["proposal"]
    path = proposal["path"]
    allowed = record["allowed_files"]
    if (
        not isinstance(allowed, list)
        or not all(isinstance(item, str) for item in allowed)
        or allowed != sorted(set(allowed))
        or path not in allowed
        or mutation["changed_files"] != [path]
    ):
        raise ValueError("path outside approval scope")
    changed = _git(
        repo,
        "diff-tree",
        "--no-commit-id",
        "-r",
        "--no-renames",
        "--name-only",
        "-z",
        base,
        candidate,
    )
    if changed != path.encode() + b"\0":
        raise ValueError("candidate changed unexpected paths")
    mode, original = _file(repo, base, path)
    new_mode, updated = _file(repo, candidate, path)
    old = proposal["old_text"].encode()
    new = proposal["new_text"].encode()
    if (
        not old
        or old == new
        or original.find(old) < 0
        or original.find(old) != original.rfind(old)
    ):
        raise ValueError("expected one unique edit")
    if mode != new_mode or updated != original.replace(old, new, 1):
        raise ValueError("candidate bytes or file mode differ from approved edit")
    diff = _git(
        repo, "diff", "--no-ext-diff", "--no-textconv", base, candidate, "--", path
    )
    if (
        diff.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").strip()
        != mutation["diff"]
    ):
        raise ValueError("candidate diff mismatch")
    _snapshot(repo, base, ref, candidate)
    return {
        "status": "LINEAGE_VERIFIED",
        "candidate_revision": candidate,
        "tree": tree,
        "path": path,
        "report_sha256": sha256,
    }


def main() -> int:
    """Check a pinned report against the operator-selected local repository."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--repository", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.report, args.sha256, args.repository)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        StopIteration,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        print(json.dumps({"status": "REJECTED", "error": str(exc)}))
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
