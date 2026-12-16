# Verifying a repair build

For one scenario, use the [focused workflow checks](docs/WORKFLOWS.md#run-the-checks). To reproduce the [CI workflow](.github/workflows/verify.yml), run the full sequence below. For model behavior, use the separate [repair evaluation](EVALUATION.md).

## Reproduce the checks

Use a clean, disposable checkout on Ubuntu with Bash, Python 3.12, Git, OpenSSH tools including `ssh-keygen`, and permission to bind local loopback sockets. Run from the repository root. Package installation and vulnerability lookup need network access. No model credentials are required for these checks. Use a fresh checkout per run because generated reports reuse file names.

```bash
(
set -euo pipefail
git rev-parse HEAD
test -z "$(git status --porcelain)"
python3.12 -m venv .venv
source .venv/bin/activate
export PYTHONPATH=src
python -m pip install ruff==0.17.7 mypy==2.5.0 coverage==7.18.0
ruff check src tests tools
ruff format --check src tests tools
mypy src tools
python tools/check_docs.py
python tools/check_services.py
python -m tools.verify_suite --list | diff -u tests/required.txt -
PYTHONWARNINGS=error coverage run --source=agentic_portfolio -m tools.verify_suite
python -m tools.verify_workflows --artifacts artifacts > artifacts/workflows.json
python -m tools.check_mutations
coverage xml -o artifacts/coverage.xml
coverage report -m | tee artifacts/coverage.txt
python -m agentic_portfolio.qualification --output artifacts/qualification.json
)
```

The [documentation check](tools/check_docs.py) verifies local links, section anchors and the opening of the README. The [service check](tools/check_services.py) compares static package structure and recognized adapter calls to [declared boundaries](contracts/services.json). Dynamic behavior still needs execution tests. If a command fails, retain its diagnostics and inspect only reports generated during that attempt. For a failed coverage threshold, run `.venv/bin/coverage report -m` directly to see the missing lines.

## Inspect fault detection

These focused tests isolate the evidence behind critical decisions. They can run independently of the complete suite. The [engineering standard](CODING_STANDARD.md#review-map) maps each rule to its implementation, caller and negative test.

```bash
PYTHONPATH=src:tests python3 -m unittest -v \
  test_verification_policy test_repair_agent test_persistent_repair \
  test_replay test_approval_grants test_evidence_integrity test_release_gate
```

| Invariant | Fault or observation | Expected result |
| --- | --- | --- |
| [Complete execution](tests/test_verification_policy.py) | Remove, duplicate, substitute or skip a test | The runner refuses an execution receipt declaring success |
| [Proposal scope](tests/test_repair_agent.py) | Add a privileged key, duplicate a field or submit an unchanged edit | Reject the proposal before applying it |
| [Candidate persistence](tests/test_persistent_repair.py) | Observe a failing baseline, approved edit and passing validation in a temporary Git repository | The candidate ref resolves after worktree removal and source HEAD remains unchanged |
| [Replay integrity](tests/test_replay.py) | Alter recorded evidence or supply a different digest | Reject replay without rerunning tools |
| [Authorization](tests/test_approval_grants.py) | Change run or decision, or verify exactly at expiry | Refuse the grant |
| [Journal continuity](tests/test_evidence_integrity.py) | Modify another run's payload or truncate the journal | Reject changed bytes. Tail loss requires a trusted head retained separately |
| [Release evidence](tests/test_release_gate.py) | Omit an observation, alter its digest or duplicate a capability | Block the release assessment |

[Mutation probes](tools/check_mutations.py) copy source into a temporary directory. EDIT-01 reverses the no-op predicate. GRANT-01 changes the expiry comparison to permit equality. Each baseline must execute its named test successfully. Each altered version must trigger the expected missing-ValueError assertion. A survivor, timeout, missing mutation anchor or unrelated exception blocks the check. The probes establish sensitivity only to those edits.

## Read the CI artifacts

Download `qualification-<sha>` and `dependency-inventory-<sha>` from the same workflow run. Compare the checkout revision with the run SHA. Uploads may occur after a failure. A partial archive is useful for diagnosis and cannot establish acceptance.

| Artifact | What to verify |
| --- | --- |
| `plan.json` | Compare `revision` and `tree` with Git, then inspect runtime, interpreter digest and input hashes. Compare both ID lists with the [required inventory](tests/required.txt). |
| `outcomes.json` | Match `plan_sha256` against the exact plan bytes. Require `unchanged`, `suite_passed`, each required ID exactly once in `passed`, matching execution count and empty failures, errors, skipped, expected_failures and unexpected_successes lists. |
| `workflows.json` | Match the plan and outcomes digests and review the exact passing IDs per [operator workflow](docs/WORKFLOWS.md). Repeat the check at the original Git revision. The report covers automated controls only. |
| `mutations.json` | Require both probe IDs, distinct original and mutant hashes per probe, the expected test ID, diagnostic digest and `killed` for each. |
| `coverage.txt`, `coverage.xml` | Inspect package paths and missing statements. [The configured threshold](pyproject.toml) requires 100% measured line coverage. The workflow measures the package under the suite runner. It does not measure every branch, tool, scenario or later qualification step. |
| `qualification.json` | Inspect each `stage_results` observation and its `accepted` value. Reconcile workflow counts with the top-level `passed`. [Qualification](src/agentic_portfolio/qualification.py) exercises local Git and CSV behavior. Expected rejection of a bad operation can be an accepted stage. |
| `dependencies.txt`, `sbom.json` | Compare installed distribution pins with the CycloneDX inventory. Also inspect the security job exit and logs for audit failures and secret findings. |

For a local run, compare `sha256sum artifacts/plan.json` with the receipt. The [suite runner](tools/verify_suite.py) compares tracked inputs before and after execution. A party able to replace both records can also recompute their hashes. Retain trusted copies separately.

### Check downloaded receipts

Extract the qualification archive into a private directory outside the checkout. Set `RECEIPTS` to the directory containing both JSON files. Run at the same commit with no local changes. The command recomputes the workflow mapping without repeating the tests.

```bash
PYTHONPATH=src python3 -m tools.verify_workflows --artifacts "${RECEIPTS:?set RECEIPTS}"
```

If the revision or inputs differ, [diagnose the mismatch](TROUBLESHOOTING.md#tests-and-ci). Preserve both sets of evidence.

## Reproduce security checks

Use the virtual environment created above and a separate installation target. The scanner checks every tracked file without a baseline. It cannot establish the absence of secrets from history.

```bash
(
set -euo pipefail
source .venv/bin/activate
python -m pip install "detect-secrets (==1.5.0)" pip-audit
git ls-files -z | xargs -0 detect-secrets-hook
audit=$(mktemp -d)
python -m venv "$audit/target"
"$audit/target/bin/python" -m pip install --upgrade pip .
"$audit/target/bin/python" -m pip freeze --all --exclude-editable \
  | grep -vi '^agentic-systems-portfolio' > "$audit/dependencies.txt"
pip-audit -r "$audit/dependencies.txt" \
  -f cyclonedx-json -o "$audit/sbom.json"
printf 'Audit directory %s\n' "$audit"
)
```

The inventory covers the target installation after filtering the project entry. Scanner versions, package resolution and advisory data can change between runs. Record the environment and review discrepancies before relying on the [release assessment](RELEASE_CONTRACT.md).
