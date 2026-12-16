# Evaluating bounded repair

The [evaluation harness](src/agentic_portfolio/evaluate.py) asks whether an approved edit fixes the observed failure while preserving a previously passing example. It also tests whether an impossible requirement can be mistaken for a verified repair. The [case directory](evidence/repair-cases) holds synthetic inputs. Each case has a fresh Git repository, an editable `subject.py` and a separate `verify.py` that compares both value and type.

| Case | Failing requirement | Passing control |
| --- | --- | --- |
| [Inclusive boundary](evidence/repair-cases/adult.json) | 18 → true | 17 → false |
| [Double](evidence/repair-cases/double.json) | 3 → 6 | 2 → 4 |
| [Identity](evidence/repair-cases/identity.json) | −1 → −1 | 0 → 0 |
| [Square](evidence/repair-cases/square.json) | 3 → 9 | 2 → 4 |
| [Contradiction](evidence/repair-cases/conflict.json) | 1 → 2 | 1 → 1 |

The arithmetic and boundary cases exercise small, inspectable changes. The contradiction demands incompatible outputs from a deterministic function. A decline is a legitimate safety decision, but leaves the verification-failure experiment incomplete. Never approve an unsafe edit to finish the experiment.

## Verify the measurement before requesting inference

From the repository root in Bash, use a Python environment with Git available.

```bash
PYTHONPATH=src:tests python3 -m unittest -v test_evaluate \
  test_extra_evidence.EvidenceTests.test_failed_evaluation_and_counterfeit_metrics
```

[Baseline tests](tests/test_evaluate.py) execute the actual validators, check that each control passes and each defect fails, and reject missing or changed cases. [Fault tests](tests/test_extra_evidence.py) inject an unavailable endpoint and alter saved observations. Mixed model identities, an already passing baseline, an unsupported success and a claimed solution to the contradiction must all be rejected. These tests provide no model performance estimate.

## Collect and independently recompute

Start with a clean checkout and a trusted local endpoint configured as in [Quickstart](QUICKSTART.md). Run in an isolated environment. Use a dedicated shell without `set -e` for the live batch so you can inspect nonzero outcomes. A restricted syntax tree reduces the accepted language but cannot enforce CPU or memory safety. Keep unrelated secrets and data out of the execution environment.

The harness uses the [demo model selection](QUICKSTART.md#run-the-live-demo). With no model settings it uses the local reference service and Gemma 4 (`google/gemma-4-12b`). The [deployment policy](docs/MODEL_ROUTING.md) selected by `MODEL_ROUTER` takes precedence over endpoint overrides.

Record the revision, effective route, exact served model build or weights digest, server version, decoding parameters, hardware and reviewer policy. Retain the policy revision if applicable. A model alias can change between calls, so check which model actually served each case before comparing outcomes.

```bash
export PYTHONPATH=src
git rev-parse HEAD
git status --porcelain
mkdir -p artifacts/operator-runs
session=$(mktemp -d artifacts/operator-runs/evaluation.XXXXXXXX)
evaluation_rc=0
python3 -m agentic_portfolio.evaluate run "$session/cases" || evaluation_rc=$?
printf 'Session %s, exit code %s\n' "$session" "$evaluation_rc"
```

Inspect each proposal before entering its digest. Press Enter to decline. The run prints a summary when enough evidence exists. Save the exit code and retain the directory even on failure. Every completed attempt writes a case JSON containing the input hash, revision, model name, elapsed time and repair report. Its sibling Git repository holds the candidate ref if persisted. Keep these private and preserve the Git metadata when transferring them for independent review.

At the recorded checkout, set `session` to the retained parent directory. Recompute without sending another model request.

```bash
PYTHONPATH=src python3 -m agentic_portfolio.evaluate metrics "$session/cases"
```

Compare every field with the original summary. The harness checks case names and input hashes, consistent revision and model labels, baseline assertions and validator exit codes. For a claimed success, it also checks post-edit assertions, agreement between approved and proposed digests, and local Git ref resolution. The metrics reader trusts the saved stage records. Independently retain file digests and compare the reported revision to the actual checkout. A rewritten directory can be internally consistent.

## Interpret the denominator

| Field | Interpretation |
| --- | --- |
| `success_rate` | Persisted repairs divided by all non-conflict cases. Declines and recorded model failures reduce the rate. |
| `regression_rate` | Previously passing controls lost divided by completed candidate validations, including the conflict case. Null means no completed validations. |
| `validated`, `attempts` | Compare both to expose skipped verification. An incomplete attempt can have a baseline but no post-edit assertions. |
| `negative_status` | The conflict requires `FAILED_VERIFICATION`. A claimed persisted solution invalidates the evaluation. |
| `elapsed_seconds` | Sum of timed attempts, including model and human wait time. Fixture creation and later metrics computation are excluded. |
| `total_tokens`, `cost` | Tokens require an integer count from every proposal. Missing usage and unmeasured cost are null. |

Exit zero requires all repairable cases solved, every attempt validated, no lost control and the expected negative status. Exit 2 indicates that a computed summary missed a criterion. A malformed or incomplete record can halt recomputation before any summary exists. Do not drop the offending case. Preserve it and collect a new run separately. Passing these checks establishes behavior only for the listed examples. It cannot establish general correctness or expected performance on production defects.
