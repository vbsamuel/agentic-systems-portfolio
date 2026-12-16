# Run and inspect a repair

Start with the offline check to verify Git and Python. Continue to the live demo only if you have an approved model endpoint. Both paths use disposable targets. To work on your own repository, see [the repair guide](REPAIR_AGENT.md).

## Get a clean checkout

These commands use Bash on Linux or Ubuntu under WSL2. Use Python 3.12 to match [CI](.github/workflows/verify.yml). Git and the Python standard library are enough for the offline repair check. The full [QA suite](QA.md) has additional requirements.

If you already have a checkout, open its root and skip the clone. Otherwise, after obtaining [authorization](LICENSE), run the following in the directory where you keep projects.

```bash
git clone https://github.com/vbsamuel/agentic-systems-portfolio.git
cd agentic-systems-portfolio
```

Run the remaining commands in the same shell. In WSL, use the Linux filesystem for temporary worktrees.

```bash
git --version
python3 --version
git status --short --branch
export PYTHONPATH=src
python3 -c 'import agentic_portfolio as p; print(p.__file__)'
```

Expect the package path to end in `src/agentic_portfolio/__init__.py`. Git should print the branch with no changed or untracked files beneath it. If you have work in progress, use a separate clean checkout for the workflow checks. [Diagnose setup problems](TROUBLESHOOTING.md#checkout-and-python).

## Check the repair controls offline

```bash
PYTHONPATH=src PYTHONWARNINGS=error python3 -m tools.verify_workflows --run W04
```

Read the final result. An individual negative test may print a rejection. A successful command exits zero and produces one JSON document on stdout. Look for `"scope": "automated_controls_only"` and a `W04` entry with the test IDs. The temporary targets are removed when the tests finish.

| What you want to check | Workflow | Expected behavior |
| --- | --- | --- |
| Reject an unsafe proposal | W03 | Extra fields, duplicate keys and no-op edits fail. |
| Check the saved commit | W04 | The approved edit survives worktree removal. Substituted Git objects fail verification. |
| Detect changed evidence | W05 | Replay rejects a wrong digest or altered journal. |

Replace `W04` with another ID to run that group. See [all workflows](docs/WORKFLOWS.md) for the operational evidence each one still needs.

## Run the live demo

The demo sends the selected source, validation command and failure output to the chosen model. Use an isolated environment without unrelated credentials. Read the [trust boundaries](BOUNDARIES.md) before approving code.

### Choose the model route

The demo checks these settings in order. The first applicable row controls the request.

| Setting | Behavior |
| --- | --- |
| `MODEL_ROUTER` or `MODEL_ROUTER_SHA256` is set | [Preview the deployment policy](docs/MODEL_ROUTING.md#inspect-a-route-without-sending-a-prompt). A pin alone cannot select a file. |
| Either `MODEL_URL` or `MODEL_NAME` is set | Both must be nonempty. Use the full chat completions URL and the exact model ID. |
| Neither applies | Use the headless reference service below. |

Check which variables are present without printing credentials or endpoint values.

```bash
python3 - <<'PY'
import os
for key in ("MODEL_ROUTER", "MODEL_ROUTER_SHA256", "MODEL_URL", "MODEL_NAME",
            "MODEL_TOKEN", "LOCAL_LLM_BASE_URL", "OPENAI_BASE_URL"):
    state = "unset" if key not in os.environ else "set" if os.environ[key] else "empty"
    print(key, state)
PY
```

### Headless reference service

On a provisioned host, the default is `google/gemma-4-12b` at `http://127.0.0.1:1234/v1/chat/completions`. The repository contains no weights. Check connectivity from the same Linux environment as the agent. This read-only probe requires curl and an endpoint that permits unauthenticated discovery.

```bash
curl --noproxy '*' --max-time 5 --fail --silent --show-error \
  http://127.0.0.1:1234/v1/models
```

An empty `data` list can mean the server is idle. A provisioned [local admission client](docs/MODEL_ROUTING.md#local-admission) can load an approved model on demand. Without that client, the service must resolve the requested model itself. [Troubleshoot connectivity and loading](TROUBLESHOOTING.md#model-service), including [a timeout during the first load](TROUBLESHOOTING.md#the-client-timed-out-but-the-model-appeared).

### Optional OpenAI-compatible endpoint

Skip this section for the default route. For another approved deployment, including DeepSeek, enter the URL and model ID supplied by the service. These prompts keep machine-specific examples out of your shell history.

```bash
read -r -p 'Full chat completions URL: ' MODEL_URL
read -r -p 'Exact model ID: ' MODEL_NAME
export MODEL_URL MODEL_NAME
```

Use HTTPS for remote endpoints. If a token is required, supply `MODEL_TOKEN` through your credential manager. Check the [routing rules](docs/MODEL_ROUTING.md) before changing providers. The demo does not read `OPENAI_BASE_URL` as a provider selector.

### Inspect the repair

```bash
rc=0
PYTHONPATH=src python3 -m agentic_portfolio.demo || rc=$?
printf 'Demo exit code %s\n' "$rc"
```

1. Save the printed **Demo directory**. Its `target/` subdirectory is the original Git repository.
2. Check the baseline. The expected diagnostic is `increment(0) returned -1, expected 1`. A missing import or command needs investigation before review.
3. Inspect the proposed path, old text, new text and rationale. The change should add one for any integer. Reject a constant answer or changes to the validator.
4. For a first run, press **Enter** to decline. Only paste the displayed `proposal_digest` if you authorize this exact edit. A fresh invocation creates a new proposal.
5. Save the final JSON line’s **sha256** separately from the report. This identifies the completed report. The earlier proposal digest cannot verify that file.

| Status | Exit | Next step |
| --- | --- | --- |
| `DECLINED` | 2 | Expected after pressing Enter. Replay the decision and stop. |
| `VERIFIED_CANDIDATE_PERSISTED` | 0 | Replay, then check the candidate against Git. |
| `FAILED_VERIFICATION` | 2 | The edited code failed validation. Inspect the recorded diff and diagnostics. |
| `FAILED`, missing report or no final JSON | Varies | [Locate the last completed step](TROUBLESHOOTING.md#repair-stopped). Check for possible effects before retrying. |

## Check the result

Use the directory and report digest from the **same attempt**. If replay fails, stop before inspecting or reusing a candidate. Keep the temporary directory until you finish. Copy the whole directory, including Git metadata, to private storage if you need to retain it.

```bash
read -r -p 'Demo directory: ' RUN_DIR
read -r -p 'Final report SHA-256: ' EXPECTED_SHA256
export EXPECTED_SHA256 REPORT="$RUN_DIR/repair.json" REPO="$RUN_DIR/target"
PYTHONPATH=src python3 -m agentic_portfolio.repair_replay "$REPORT" \
  --sha256 "$EXPECTED_SHA256" --journal "$REPORT.events.jsonl"
```

A successful replay verifies the recorded sequence. Read the returned status. For a decline, expect `DECLINED` and a null candidate revision. For `INVALID_EVIDENCE`, [stop and preserve the files](TROUBLESHOOTING.md#evidence-and-git). To inspect the report visually, [build an offline view](WORKBENCH.md).

## Inspect a persisted candidate

Only run this block after replay returns `VERIFIED_CANDIDATE_PERSISTED`. The subshell stops at the first failed check.

```bash
(
  set -eu
  PYTHONPATH=src python3 -m tools.verify_candidate "$REPORT" \
    --sha256 "$EXPECTED_SHA256" --repository "$REPO"
  REF=$(python3 -c 'import json,sys,pathlib; print(json.loads(pathlib.Path(sys.argv[1]).read_bytes())["candidate_ref"])' "$REPORT")
  git -C "$REPO" status --short
  git -C "$REPO" show --stat "$REF"
  git -C "$REPO" diff HEAD "$REF" -- arithmetic.py
)
```

Expect `LINEAGE_VERIFIED`, an empty working-tree status and only the reviewed change to `arithmetic.py`. Inspect the diff before considering a merge. The demo never advances the source branch.

## If the demo stops

Use the [troubleshooting guide](TROUBLESHOOTING.md) for the exact symptom. Keep the original run directory and final digest. Do not rerun a write to discover whether the first attempt succeeded.
