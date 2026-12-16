# Real Engineering Repair Agent

`repair_agent.py` is an executable model-to-mutation loop, not a synthetic
diagnostic prompt. It requires the configured repository to contain an actual
failing test and the model to propose a structured source change.

The agent always creates a **disposable Git worktree**, reproduces the failure,
reads allowlisted real files, calls the configured OpenAI-compatible local
model, checks an exact unique edit precondition, applies the proposed edit
only after a person reviews the proposal and enters its run-specific digest, captures the Git diff and executes the
independent test command again. It rejects initially passing tests and
unauthorized paths.

The original branch and checked-out files are not modified. On successful
verification, a real Git commit is created and retained under
`refs/agentic-repairs/<candidate-sha>` in the original Git object database.
Inspect it with `git show <candidate-sha>`; it is **not** merged, deployed,
or considered approved for release.
The model is untrusted; source files may contain adversarial instructions.
Run only on a disposable trusted development machine. No OS-level sandbox
or full agent security isolation has been implemented.

## Try a synthetic defect

Use Python, Git, and a running local OpenAI-compatible model server. In a
Bash shell at the project root, set the chat completions URL and exact loaded
model ID. The server may require `MODEL_TOKEN` as well. For example,

```bash
export MODEL_URL=http://127.0.0.1:1234/v1/chat/completions
export MODEL_NAME='replace-with-loaded-model-id'
PYTHONPATH=src python3 -m agentic_portfolio.demo
```

The command creates a new temporary Git repository and prints its parent
directory. Read the baseline failure, path, old text, new text and rationale.
Source and model output may contain malicious instructions. Decline unexpected
edits with Enter. To allow the edit, paste the displayed `proposal_digest` at
the prompt. The validator checks a restricted arithmetic syntax before importing
the edited function and checks its behavior on multiple inputs. A model can
produce a rejected proposal or fail validation.

Inspect `repair.json` in the printed directory. On success, run
`git -C target show <candidate_ref>` from that directory with the actual ref
from the report. The directory is retained for inspection until you or the OS
remove it. No inference service is bundled. Missing configuration, unreachable
models and rejected proposals cannot qualify as successful runs.

## Configuration

Use one JSON file **outside version control** containing:

```json
{
  "model_endpoint": {
    "url": "http://127.0.0.1:1234/v1/chat/completions",
    "token": "local-development-only",
    "model": "deepseek/deepseek-r1-0528-qwen3-8b",
    "timeout_seconds": 180,
    "max_response_bytes": 100000,
    "system_prompt": "Return exact JSON source edits with evidence. Do not invent tool results."
  },
  "engineering": {
    "repository": "/absolute/path/to/actual/defective/repository",
    "allowed_files": ["src/file_with_observed_defect.py"],
    "validation_command": ["python3", "-m", "unittest", "discover", "-s", "tests"],
    "timeout_seconds": 120,
    "commit_identity": {"name": "Engineering Agent", "email": "agent@example.invalid"}
  }
}
```

The paths are examples for the configuration schema, **not preexisting
services or files**. Configure them from the actual repository being repaired.

Run:

```bash
PYTHONPATH=src python3 -m agentic_portfolio.repair_agent \
  --config /actual/path/to/runtime.json \
  --output artifacts/repair-execution.json --approve
```

Use a fresh output path outside the target repository. Omit `--approve` for
a preview. A preview cannot be resumed. Each invocation calls the model anew
after a failing baseline and computes a SHA-256 digest binding the proposal,
repository, base revision, validation arguments and fresh run identifier.
The interactive prompt reviews that invocation's exact edit. The digest
prevents accidental reuse across runs. It does not authenticate a signer.
The Python callback and operator terminal are trusted.

Only `VERIFIED_CANDIDATE_PERSISTED` exits successfully. Check the baseline
diagnostics yourself because any nonzero exit can indicate an environment
failure. Keep reports local until reviewed for sensitive paths, source and
logs. Only allowlist implementation files. Run in a disposable environment
without credentials. Validation, Git configuration and approved code can
access the host. A worktree and a test suite alone cannot establish that a
patch is safe or detect all attempts to game tests.

## Replay and recovery

The standalone runner creates a private report and a sibling file ending in
`.events.jsonl`. Preserve the printed SHA-256 separately. See the
[decision model and verification commands](SERVICE_MODEL.md) for deterministic
replay, independent Git object checks and recovery after an incomplete write.
