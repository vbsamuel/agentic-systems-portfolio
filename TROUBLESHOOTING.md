# Troubleshooting

Start with the last thing you saw. Keep the original terminal output, report digest and run directory together. If a request could have changed Git or an external service, inspect the current state before trying again.

| Symptom | Start here |
| --- | --- |
| Import error, wrong directory or dirty checkout | [Checkout and Python](#checkout-and-python) |
| Unexpected provider, incomplete settings or policy rejection | [Model selection](#model-selection) |
| Connection refused, empty model list, timeout or malformed response | [Model service](#model-service) |
| No proposal, unexpected exit 2 or failed validation | [Repair stopped](#repair-stopped) |
| Missing digest, truncated journal or changed ref | [Evidence and Git](#evidence-and-git) |
| Failed test group, stale receipt or missing coverage | [Tests and CI](#tests-and-ci) |
| Stale display, lost write response or blocked release | [Monitoring and publication](#monitoring-and-publication) |

## Checkout and Python

Run these checks in the shell that failed. They do not contact a model.

```bash
pwd
git rev-parse --show-toplevel
git status --short --branch
command -v python3
python3 --version
PYTHONPATH=src python3 -c 'import agentic_portfolio as p; print(p.__file__)'
```

- **No Git repository.** Use a Git clone. A ZIP download lacks the revision and object database needed for verification.
- **No module named `tools` or `agentic_portfolio`.** Change to the portfolio root, where `tools/` and `src/` are siblings. Run `export PYTHONPATH=src` again in a new shell. The target project is a separate repository.
- **Wrong interpreter.** Use Python 3.12 for parity with CI. In WSL, run Git, Python and the validator inside the same distribution. Check that `command -v python3` points to a Linux interpreter. For a missing `venv` or `ensurepip`, install the matching Python venv package using your system package manager.
- **Dirty checkout.** Workflow receipts require a clean portfolio checkout. A repair also requires a clean target. Inspect `git status --porcelain -uall` in each. Preserve unrelated work. Run checks from a separate clean clone and write private files outside both trees.

## Model selection

Use the [settings check](QUICKSTART.md#choose-the-model-route) to see which variables exist. Never paste tokens, private settings files or a full environment dump into an issue.

| Observation | Check and recovery |
| --- | --- |
| The wrong model was selected | Inspect the policy receipt first. Match its selected name and deployment digest to the approved file. A managed route replaces the caller’s credentials and URL. Stop if the destination is unexpected. |
| `MODEL_ROUTER path required` or `digest mismatch` | Verify that the file is readable from this shell and that the trusted pin belongs to these exact bytes. A line-ending change affects the hash. Recover the approved pair from the deployment owner. |
| `no eligible deployment` | Compare the task’s required capabilities with each permitted entry. Check for an empty list or the wrong task. Do not add an unapproved provider to get past the check. |
| `insufficient evidence or failed calibration gate` | Check training and held-out support for every eligible deployment. A changed revision has a new fingerprint. Reproduce the [held-out evaluation](docs/MODEL_ROUTING.md#derive-and-evaluate-a-candidate-policy). |
| `Set MODEL_URL and MODEL_NAME` | Supply both nonempty values. For the default route in an unmanaged shell, remove both overrides and any obsolete token. An empty assignment still counts as present. |
| `LOCAL_LLM_BASE_URL must be the loopback reference endpoint` | The default base is `http://127.0.0.1:1234/v1`. For a different approved deployment use the complete URL and model pair or the managed policy. |
| `deployment credential missing` | The selected deployment names an environment variable in `token_env`. Have the secret manager inject the credential into this process. The local admission client manages its own authentication. |

## Model service

Check the listener from the same host or WSL distribution as the Python process. This example probes the default local endpoint without a token. It sends no prompt.

```bash
curl --noproxy '*' --connect-timeout 3 --max-time 5 --silent --show-error \
  --write-out '\nHTTP %{http_code}\n' http://127.0.0.1:1234/v1/models
```

| Result | Next action |
| --- | --- |
| HTTP 000, refused or timed out | Check the host, port and service health. In WSL, `ss -ltn 'sport = :1234'` shows the Linux listener. Check that the service owner provisioned loopback access. Do not expose the port on all interfaces. |
| HTTP 401 or 403 | Confirm the service’s authentication requirements. The anonymous probe can fail while authenticated inference works. Keep credentials out of command history. |
| HTTP 404 | Check the route. Discovery uses `/v1/models`. OpenAI-compatible chat uses `/v1/chat/completions`. Native Ollama chat uses `/api/chat` with a different request body. |
| HTTP 200 and no resident models | Check the provisioned inventory. On an LM Studio host, `lms ls --json` lists local deployments and `lms ps --json` shows residency. An empty resident list alone does not establish a fault. |
| `local admission or inference failed` | Check the host client’s event record, model fingerprint, context limit, free GPU memory and active reservation. A busy client may refuse immediately. Wait for the owner to finish. Never delete a live lock or unload someone else’s model. |
| `unexpected model identity` | Compare the canonical served ID to the managed request. A provider may expand an alias. Inspect what was actually sent before repeating the call. |
| `incomplete model response`, byte limit or invalid JSON | Check the completion reason, configured output budget and server support for structured responses. The repair parser expects a single JSON object with four string fields. Markdown fences and commentary invalidate it. Preserve the failure and review a fresh proposal. |

### The client timed out but the model appeared

A load can outlive the client that requested it. For example, a first attempt may end at `model_request` with `local admission or inference failed (exit 1)` while the model later becomes idle. Exit 1 alone does not identify a timeout.

1. Save the failed report and replay it with the original digest. For this failure path, expect `FAILED`, no proposal and no mutation. If you see a later stage, follow [repair recovery](REPAIR_AGENT.md#recover-after-an-interruption).
2. Compare the host’s load log with the client deadline. Check the resident model ID, context, queue and available memory. On an LM Studio host, use `lms ps --json`. A matching name alone does not establish readiness.
3. If a load is still active, wait. Do not start a second load. Once the approved deployment is ready and the first attempt has no unresolved effects, run the demo again in a fresh directory. Record this as a separate warm attempt. A successful retry does not turn the first attempt into a successful cold start.

If the host is unavailable, the [offline repair check](QUICKSTART.md#check-the-repair-controls-offline) still exercises the Git and validator paths. It cannot establish live model readiness.

## Repair stopped

The demo prints the temporary directory before it calls the model. The standalone repair command writes to the path you supplied. Inspect the final JSON line and the report’s last stage. Exit code 2 covers several different outcomes.

| Last observation | Interpretation and action |
| --- | --- |
| No report, permission error or `FileExistsError` | Check the config path and output parent. Use a new private directory outside the target. The runner reserves both report and sidecar paths exclusively. Preserve any partial files. |
| `baseline tests already pass` | The command did not reproduce the defect. Check the base commit, test discovery and selected assertion. |
| Baseline failed with an import or tooling error | Fix the environment before reviewing an edit. The validator runs from the detached checkout with `PYTHONPATH` removed. Use an absolute interpreter path when the target depends on a particular virtual environment. |
| `invalid allowlisted paths`, symlink or unauthorized path | Check that each entry is a normalized, tracked, repository-relative file. Keep validators and build settings out of the allowlist. |
| `proposal precondition not unique` | The old text is absent or occurs multiple times. Compare exact whitespace and context. Require a fresh, unambiguous proposal. |
| `AWAITING_APPROVAL` | A preview ended without editing. A new run with `--approve` prompts for a fresh decision. |
| `DECLINED` or `approval digest mismatch` | A blank response declines. Any other nonmatching response fails. An earlier proposal digest cannot approve a new run. |
| `FAILED_VERIFICATION` | The proposed change was applied in the worktree but its check failed. Compare the two diagnostics and the diff. No verified candidate should be saved. |
| Timeout, source drift, validation side effects or interrupted persistence | Inspect running children, source status, worktrees and refs. Follow [interruption recovery](REPAIR_AGENT.md#recover-after-an-interruption) before another attempt. |

## Evidence and Git

Use the report and directory variables from [the result check](QUICKSTART.md#check-the-result). This inspection lists files and refs without changing them.

```bash
ls -l -- "${REPORT:?set REPORT}" "$REPORT.events.jsonl"
git -C "${REPO:?set REPO}" status --short --branch
git -C "$REPO" worktree list --porcelain
git -C "$REPO" for-each-ref --format='%(objectname) %(refname)' refs/agentic-repairs/
```

- **File digest mismatch.** Use the final report SHA-256 retained separately, not the proposal digest or the Git commit ID. If that value is lost, the original identity is unresolved. Rehashing the current file cannot recover it.
- **Journal does not match report.** Pair the report with its original `.events.jsonl` sidecar, including the final terminal record. Do not append a missing line or drop journal verification to obtain a pass.
- **Replay succeeds but there is no candidate.** A replayed decline, preview or failure is consistent with no candidate. Only a persisted candidate should advance to [Git verification](QUICKSTART.md#inspect-a-persisted-candidate).
- **Base drift or candidate ref drift.** Confirm that `REPO` is the original target. A fresh clone may omit private refs. Preserve the original repository and the ref list. Do not reset a branch or recreate a ref to make evidence match.

## Tests and CI

Run [the QA sequence](QA.md#reproduce-the-checks) from a clean checkout. Use the checkout revision recorded in the plan, especially for a pull request.

- **A test prints `FAILED` or `REJECTED`.** Some tests deliberately cause a rejection. Check the runner’s exit status and final summary. For a focused run, capture stdout and stderr separately.
- **Missing, duplicated or skipped ID.** Compare discovery with the [inventory](CODING_STANDARD.md#verification-and-evidence). Investigate import failures and unintended renames before changing the list.
- **`plan, input, revision or digest mismatch`.** Use the unmodified plan and outcomes from one run. For a new revision, generate fresh receipts. Keep failed runs separate. A file downloaded from another revision cannot validate this checkout.
- **Coverage below threshold.** Run `.venv/bin/coverage report -m` from the checkout after the documented QA run and inspect the missed statements. Reproduce the missing behavior in a test before rerunning the full suite.
- **A CLI reference is missing.** Use the repository root and the matching revision. Run `python3 tools/check_docs.py` for broken links and `python3 tools/check_services.py` for contract drift.

## Monitoring and publication

A standalone repair has a JSONL sidecar. An integrated run can also have SQLite events and an effect ledger. Use the [monitor endpoints](LIVE_MONITOR.md#diagnose-a-stale-view) to distinguish a stale browser tab from an unreadable report.

A timeout after a publication request can follow a committed write. Preserve the run directory, reconcile the original effect ID against an independent readback and follow [W10](docs/WORKFLOWS.md#w10-recover-an-interrupted-operation). Never repeat the signing command to test connectivity. A [blocked release](RELEASE_CONTRACT.md) requires inspection of each missing or invalid observation.

When asking for help, include the source revision, Python and Git versions, command name, exit status, stage and a redacted error. Exclude credentials, private paths, source text, model output and raw reports.
