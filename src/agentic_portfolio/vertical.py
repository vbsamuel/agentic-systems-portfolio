"""One-command live vertical: real local LM inference, Git mutation, HTTP publication.

The defect fixture and catalog scenario are explicitly configurable. The
service is a SQLite-backed HTTP API, not a mocked adapter. Does not represent
a customer deployment. No remote Git push or external publishing system used.
"""

import argparse
import json
import secrets
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .live_e2e import execute
from .product_service import create_db, serve


def git(cwd: str | Path, *args: str) -> str:
    """Return trimmed output from a checked Git command in the project directory."""
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
    ).stdout.strip()


@contextmanager
def operator_lock(lock_path: Path) -> Iterator[None]:
    """Acquire an exclusive nonblocking process lock until the file closes."""
    with lock_path.open("a+b") as guard:
        try:
            if sys.platform == "win32":
                import msvcrt

                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(guard.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError) as exc:
            raise RuntimeError(
                "another operator execution holds this run lock"
            ) from exc
        yield


def run(configuration: dict[str, Any], output: str | Path) -> dict[str, Any]:
    """Prevent concurrent operators from mutating the same run and report."""
    lock_path = Path(output).with_suffix(".operator.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with operator_lock(lock_path):
        return _run(configuration, output)


def _run(configuration: dict[str, Any], output: str | Path) -> dict[str, Any]:
    spec = configuration["vertical"]
    root = Path(spec["workspace"]).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    project = root / "defective_project"
    project.mkdir(exist_ok=True)
    if not (project / ".git").exists():
        git(project, "init", "-q")
        for filename, source in spec["project_files"].items():
            path = project / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        git(project, "add", ".")
        git(
            project,
            "-c",
            "user.name=" + spec["commit_identity"]["name"],
            "-c",
            "user.email=" + spec["commit_identity"]["email"],
            "commit",
            "-qm",
            "baseline observed defect",
        )
    if git(project, "status", "--porcelain"):
        raise ValueError("defective project is not clean")
    database = root / "catalog.db"
    create_db(str(database), spec["authoritative_products"], spec["published_products"])
    token = secrets.token_urlsafe(32)
    server = serve(str(database), token, "127.0.0.1", 0)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        base = "http://127.0.0.1:" + str(server.server_port)
        config = {
            "model_endpoint": configuration["model_endpoint"],
            "catalog_model_endpoint": configuration.get(
                "catalog_model_endpoint", configuration["model_endpoint"]
            ),
            "engineering": {
                "repository": str(project),
                "allowed_files": spec["allowed_files"],
                "validation_command": spec["validation_command"],
                "timeout_seconds": spec["timeout_seconds"],
                "commit_identity": spec["commit_identity"],
            },
            "catalog": {
                "authoritative": {
                    "url": base + "/catalog",
                    "token": token,
                    "timeout_seconds": spec["http_timeout_seconds"],
                },
                "published": {
                    "url": base + "/published",
                    "token": token,
                    "timeout_seconds": spec["http_timeout_seconds"],
                },
            },
            "approvals": configuration["approvals"],
            "catalog_model_driven": configuration.get("catalog_model_driven", False),
            "catalog_approved_digest": configuration.get("catalog_approved_digest"),
            "catalog_authority_policy": configuration.get("catalog_authority_policy"),
            "catalog_approval_grant": configuration.get("catalog_approval_grant"),
            "catalog_approval_grant_file": configuration.get(
                "catalog_approval_grant_file"
            ),
            "approval_verification_key": configuration.get("approval_verification_key"),
            "approval_allowed_signers_file": configuration.get(
                "approval_allowed_signers_file"
            ),
            "resume_verified_engineering": configuration.get(
                "resume_verified_engineering", False
            ),
        }
        result = execute(config, output)
        result["vertical_workspace"] = str(root)
        result["service_database"] = str(database)
        result["execution_scope"] = (
            "REAL_LOCAL_GIT_LM_STUDIO_SQLITE_HTTP_NOT_EXTERNAL_PRODUCTION"
        )
        from .live_e2e import atomic_json

        atomic_json(output, result)
        return result
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def main() -> int:
    """Run the local Git and HTTP workflow and print its final state."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    try:
        result = run(json.loads(Path(args.config).read_text()), args.output)
        print(
            json.dumps(
                {
                    "status": result["state"],
                    "report": args.output,
                    "run_id": result["run_id"],
                }
            )
        )
        return 0 if result["state"] == "PASS" else 2
    except Exception as error:
        print(
            json.dumps(
                {"status": "FAILED", "error": type(error).__name__ + ": " + str(error)}
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
