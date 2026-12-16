# Engineering standard for this repository

This standard applies to changes to the Python package, its tests, verification tools and workflows. It describes the controls for a local reference implementation. A passing build authorizes neither a production release nor an external write.

## Before editing

1. State the requested behavior, current behavior, affected callers and owner of each effect in the PR. Record the base commit and the failing observation. For a new feature, identify the missing behavior and add a failing contract test.
2. Describe inputs, preconditions, allowed state transitions, failure states, timeout, affected data and recovery. Identify the trusted decision maker. If the change expands authority, resolve that decision before implementing it.
3. Map each changed invariant to a source symbol, a caller, an independent observation and a negative test. Extend the table below for new boundaries. Preserve the test population during refactoring. Explain any replacement or retirement in the PR.

## Implementation rules

- Keep one owner for each state transition. Reuse the existing journal, grant verifier and effect ledger. Separate proposal, authorization, execution and readback. Never let a model, log line or retrieved document grant permission.
- Validate dynamic input before applying it. Reject unexpected keys, types, unapproved paths, expired approvals and ambiguous identities. Bind approval to the reviewed content and operation. Treat a changed input as a new review.
- Give every function a typed signature, including return types. Document public modules, classes, functions and methods. State the observable result and material side effects. Prefer precise domain types. Limit dynamic dictionary values to boundaries where data varies. Document units in names or contracts.
- Use the project Ruff configuration for imports, formatting and lint. Check the package and verification tools with mypy. Do not hide a failed check using an exclusion, a type suppression, a bare exception handler or an empty success response.
- Use explicit argument vectors, finite deadlines and bounded reads for external operations. Close files, sockets and database transactions on every path. Record the uncertain state of an interrupted write and inspect the external target before retrying. A process exit alone cannot prove a durable effect.
- Include reason, stage and recovery action in failures. Avoid secrets, private paths and raw untrusted content in public artifacts. Treat local run files as private. Use generated fixtures with documented provenance and isolate fault injection in tests.
- Describe the complexity and resource limits of new work that scales with input, retries, concurrency or inference. Report unknown cost as unknown. Support a performance claim with an environment, workload, unit and reproducible measurement.

## Review map

| Rule | Implementation and caller | Required observable behavior | Falsifier |
| --- | --- | --- | --- |
| EDIT-01 | [parse_proposal and execute](src/agentic_portfolio/repair_agent.py) called by [demo](src/agentic_portfolio/demo.py) | Reject unchanged text before editing. A successful validation retains a reviewable ref while the source checkout stays clean. | [No-op proposal](tests/test_repair_agent.py) and [stale approval, changed result and Git readback](tests/test_persistent_repair.py) |
| GRANT-01 | [verify](src/agentic_portfolio/approval_grants.py) called by [model_governed_reconcile](src/agentic_portfolio/catalog_agent.py) | A grant expires at its stated deadline and is valid only for the bound review. | [Equality at expiry](tests/test_approval_grants.py) and [altered reviewer](tests/test_evidence_integrity.py) |
| EFFECT-01 | [EffectLedger.reconcile](src/agentic_portfolio/effect_ledger.py) called during publication recovery | Inspect the last committed state before any repeated write. | [Interrupted publication and readback](tests/test_effect_recovery_vertical.py) |
| EVIDENCE-01 | [EventJournal.verified_read](src/agentic_portfolio/event_journal.py) used for [operator review](src/agentic_portfolio/workbench.py) | Tampered evidence blocks the view. A separately protected head is needed to detect truncation. | [Changed event and deleted tail](tests/test_evidence_integrity.py) |
| RELEASE-01 | [assess](src/agentic_portfolio/release_gate.py) called by the release CLI | Missing, mismatched or local-only evidence blocks production qualification. | [Missing evidence and fixtures](tests/test_release_gate.py) |

## Verification and evidence

Run the [quality commands](QA.md#reproduce-the-checks) at the repository root in a clean checkout. Use the versions in [CI](.github/workflows/verify.yml). The [coverage policy](pyproject.toml) requires every measured executable line of the package to run. Branch coverage, input coverage, fault detection, live inference and production safety are separate questions.

When adding a test module, assign it to one workflow in the [operator guide](docs/WORKFLOWS.md). The workflow check rejects missing and duplicate module assignments. Run a focused group from a clean checkout after committing the changes on your branch.

The [test inventory](tests/required.txt) is reviewed source. To propose a change, compare discovery with the inventory before editing it.

```sh
PYTHONPATH=src python3 -m tools.verify_suite --list | diff -u tests/required.txt -
```

The [runner](tools/verify_suite.py) captures a plan before running cases and compares the required, discovered and successful IDs. Duplicate, missing, substituted, skipped and unexpected cases block acceptance. Inspect the [runner tests](tests/test_verification_policy.py). A missing receipt or an interrupted run is inconclusive and blocks acceptance. A reviewer must check inventory reductions against the base branch. Someone who can rewrite both the suite and the runner can defeat these local checks.

The [mutation checks](tools/check_mutations.py) copy source to a temporary directory and run each test against the original and a changed predicate. EDIT-01 reverses the no-op guard. GRANT-01 permits equality at expiry. The original must pass. The changed copy must fail the expected assertion. A timeout, import error or surviving change blocks the job. These probes cover only the named predicates.

Review the plan, outcomes, workflow receipts, mutation results, coverage and qualification report from the same workflow run. Check the revision, file hashes and runner identity before relying on them. The Git identities describe the checkout. The file hashes describe measured inputs, including local modifications. A changed policy, dependency, oracle, environment or source requires fresh verification. Reports are local observations without independent signatures.

## Merge and release

Use a branch and PR. Include the command transcript, observed differences, residual risks and rollback procedure. Revert the code through review. Resolve outstanding external effects through their ledger and independent readback. Never infer that reverting source undid a remote write. Keep independent QE review, rights clearance, claim approval and release authorization separate from CI.
