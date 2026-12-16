# Run and inspect a repair

Use a disposable Linux environment with Git and Python 3.12, matching [CI](.github/workflows/verify.yml). The package uses the Python standard library at runtime. These instructions are for users authorized under the [license](LICENSE).

From the repository root, record the revision and check for local changes.

```sh
git --version
python3 --version
git rev-parse HEAD
git status --short
export PYTHONPATH=src
```

## Check the repair controls offline

This path needs no model, API key or external network service. Each test creates temporary repositories or files. The tests supply controlled inputs to the model and approval boundaries.

```sh
python3 -m unittest discover -s tests -p 'test_persistent_repair.py' -v
python3 -m unittest discover -s tests -p 'test_candidate_lineage.py' -v
python3 -m unittest discover -s tests -p 'test_replay.py' -v
```

| Test | What to look for |
| --- | --- |
| [Persistent repair](tests/test_persistent_repair.py) | A wrong replacement fails validation and gets no candidate ref. A valid replacement persists while the source branch and original file stay unchanged. |
| [Candidate lineage](tests/test_candidate_lineage.py) | Even a report with recomputed hashes cannot make the Git verifier accept a substituted parent, extra changed file or incorrect blob. |
| [Replay](tests/test_replay.py) | Replaying the same evidence produces the same decision without running a subprocess. Tampering with the file, journal or decision must be rejected. |

Read the final unittest result for each command. An individual test can intentionally print `REJECTED` while checking a negative case. An unexpected failure in the unittest summary requires investigation. The [QA guide](QA.md) covers the full suite and coverage.

## Run the live demo

Choose your model before running the demo. Check the [data boundary](BOUNDARIES.md) first. If `MODEL_ROUTER` points to a [deployment policy](docs/MODEL_ROUTING.md), that policy takes precedence for **all model calls**. Confirm the selected destination can receive the inputs.

### Headless reference service

The default is `google/gemma-4-12b` at `http://127.0.0.1:1234/v1/chat/completions`. Use a provisioned host. A managed host can expose the [admission client](docs/MODEL_ROUTING.md#local-admission) for automatic loading. Check the service from the same Linux environment as the agent.

```sh
export LOCAL_LLM_BASE_URL=http://127.0.0.1:1234/v1
export OPENAI_BASE_URL="$LOCAL_LLM_BASE_URL"
curl --noproxy '*' --max-time 5 --fail --silent --show-error "$LOCAL_LLM_BASE_URL/models"
```

An empty list can indicate a healthy idle service with automatic loading disabled. Check the detailed inventory and deployment policy before interpreting it as a missing artifact.

### Optional OpenAI-compatible endpoint

Without a deployment policy, you can select another server, including one serving DeepSeek. Set both variables in the same shell. Replace the example URL and model ID with the full chat completions endpoint and exact identifier your server accepts. Supply `MODEL_TOKEN` through the environment if authentication is required. Keep credentials out of shell history.

```sh
export MODEL_URL='http://127.0.0.1:1234/v1/chat/completions'
export MODEL_NAME='replace-with-your-loaded-model-id'
```

### Inspect the repair

Run this command after choosing a route. For the local reference deployment, skip the optional exports above.

```sh
python3 -m agentic_portfolio.demo
```

1. Copy the printed demo directory. It contains the original repository under `target/`.
2. Read the baseline diagnostic. It should report that `increment(0)` returned `-1` when `1` was expected. Stop if the failure came from a missing dependency or an unrelated exception.
3. Inspect the path, old text, new text and rationale. A valid arithmetic repair should work for unseen inputs. Reject changes that bypass checks, depend on a particular test input or introduce side effects.
4. Press Enter to decline. To authorize the displayed edit, paste that run's `proposal_digest`. A new invocation requires a new decision.
5. Save the final `sha256` value separately from the report. This is the digest of the **finished report**. The earlier proposal digest authorized the edit and cannot verify the report file.

## Check the result

Set `RUN_DIR` to the printed directory and `EXPECTED_SHA256` to the separately recorded report digest. Stay in the portfolio root.

```sh
export REPORT="$RUN_DIR/repair.json"
export REPO="$RUN_DIR/target"
python3 -m agentic_portfolio.repair_replay "$REPORT" \
  --sha256 "$EXPECTED_SHA256" --journal "$REPORT.events.jsonl"
```

Read the returned `status`. A valid record of a failed attempt can replay successfully. Only proceed to Git inspection for `VERIFIED_CANDIDATE_PERSISTED`. Stop if the verifier rejects the report.

```sh
python3 -m tools.verify_candidate "$REPORT" --sha256 "$EXPECTED_SHA256" --repository "$REPO"
```

After `LINEAGE_VERIFIED`, inspect the ref and diff.

```sh
REF=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["candidate_ref"])' "$REPORT")
git -C "$REPO" status --short
git -C "$REPO" show --stat "$REF"
git -C "$REPO" diff HEAD "$REF" -- arithmetic.py
```

Expect an empty working-tree status and a diff confined to the proposed edit. Keep the original repository, report and sidecar together while investigating. Temporary directories may be reclaimed by the operating system.

## If the demo stops

| Symptom | Next check |
| --- | --- |
| Unexpected provider | Check `MODEL_ROUTER` and its policy first. Then check whether the shell supplies both `MODEL_URL` and `MODEL_NAME`. |
| Local model unavailable | Check service readiness, the exact inventory key, GPU reservation and active work. |
| Connection refused or invalid response | Check the server address, loaded model and response contract. The runner does not substitute a fallback answer. |
| `DECLINED` or `AWAITING_APPROVAL` | No candidate is expected. A preview does not grant permission for a later run. |
| `FAILED_VERIFICATION` | Compare baseline and post-edit diagnostics. Preserve the failing example and keep the validator unchanged. |
| Missing terminal record, changed digest or ref drift | Stop. Follow the [recovery procedure](REPAIR_AGENT.md#recover-after-an-interruption) before another attempt. |
