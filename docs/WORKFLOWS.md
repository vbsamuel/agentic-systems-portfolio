# Operator workflows and acceptance checks

Start with the decision you need to make. Each workflow separates the **automated check** of a control from the **operational result** of a specific run. A test that correctly blocks an unauthorized write can pass while the requested publication remains blocked.

| I need to… | Start here | What I can decide |
| --- | --- | --- |
| Select a model and prove it answered | [W01](#w01-choose-an-approved-model) → [W02](#w02-check-a-live-local-request) | Is the destination permitted, responsive and identified? |
| Review a fix | [W03](#w03-refuse-an-unsafe-repair) → [W04](#w04-verify-an-approved-repair) → [W05](#w05-replay-a-disputed-decision) | Was a change authorized, tested and preserved exactly? |
| Compare deployments | [W06](#w06-measure-repair-quality) → [W07](#w07-evaluate-a-routing-update) | Does a new policy have evidence on unseen work? |
| Correct a product listing | [W08](#w08-investigate-a-product-discrepancy) → [W09](#w09-authorize-and-verify-a-publication) | Do the observations justify a write, and did it take effect? |
| Resolve an interruption | [W10](#w10-recover-an-interrupted-operation) → [W11](#w11-inspect-a-run-without-changing-it) | Is a prior effect known, missing or uncertain? |
| Evaluate readiness | [W12](#w12-measure-replay-overhead) → [W13](#w13-qualify-local-behavior) → [W14](#w14-assess-release-evidence) | Which performance and release claims have direct support? |

## Run the checks

Use a clean, authorized Linux checkout with Python 3.12, Git and OpenSSH. Use a disposable environment with no unrelated credentials. These controls use temporary repositories, local services and controlled inputs. No downloaded model, production account or live signing key is needed. From the repository root, run one workflow by replacing W04 with its ID.

```bash
export PYTHONPATH=src
export PYTHONWARNINGS=error
python3 -m tools.verify_workflows --run W04
```

For the complete automated record, use a fresh checkout or move previous artifacts out of the way. Run the following in a Bash subshell so a failed command stops the sequence. Retain the plan, outcomes and workflow report together.

```bash
(
  set -eu
  export PYTHONPATH=src PYTHONWARNINGS=error
  python3 -m tools.verify_suite
  python3 -m tools.verify_workflows --artifacts artifacts > artifacts/workflows.json
  cat artifacts/workflows.json
)
```

The [verifier](../tools/verify_workflows.py) assigns each required test to one primary workflow by module. Some tests exercise more than one capability. Each module appears once to avoid counting its passes twice. A focused run executes its listed IDs. Standard output carries one JSON receipt on success. Progress and diagnostics go to standard error. Keep both streams separate. The full check reads [the inventory](../tests/required.txt), compares the checkout, input hashes, plan and outcome records and requires every ID to pass exactly once. It rejects skips, expected failures, duplicate records and missing cases. Exit zero covers only the listed automated controls. Exit two blocks acceptance. Read stderr before retrying. The verifier checks consistency. It cannot authenticate a rewritten plan and receipt or distinguish two runs at identical inputs. Retain the CI run ID and protect both file digests independently. A stale report, an empty output file or a command that never started supplies no passing evidence.

## Decide before testing

1. **Specify the outcome.** Record the workflow ID, starting state, allowed mutations, expected terminal state and an independent observation that could disprove it. Set any time or quality budget before seeing the results.
2. **Separate trials.** Use a fresh directory for each attempt. Record Git revision, input digests, model and policy identity, host, UTC time, exit status and observed side effects. Preserve the first attempt even if a retry passes. Store digests independently of the artifacts they protect.
3. **Classify each trial.** Use **accepted** when both the expected state and independent observation match. Use **failed** for contradictory evidence or an unauthorized effect. Use **inconclusive** for missing, ambiguous or untrusted evidence. Only an expected refusal with a verified absence of the forbidden effect counts as an accepted negative trial.
4. **Report denominators.** For each workflow report accepted, failed and inconclusive counts over all planned trials. Count unexecuted trials as inconclusive. Separate negative controls from attempts to achieve a business result. For zero observations report *unknown*. Never average unrelated workflows into a release score.

If a command fails, use the [symptom guide](../TROUBLESHOOTING.md) before repeating the attempt. The operating steps below require separate, authorized inputs. Keep source, model output, journals and signing material private. Perform fault injection only on disposable copies.

## Record one decision per trial

Copy this row for each attempt. Replace every bracketed item with the observed value or a reason it is unknown. Keep the expected result fixed when collecting the observation.

| Trial and scope | Starting evidence | Expected result and limit | Observed result | Independent check | Decision and action |
| --- | --- | --- | --- | --- | --- |
| [workflow ID, run ID, UTC, local or external] | [commit, policy and input digests] | [terminal state, allowed effects and budget] | [exit, state, numerator, denominator and units] | [verifier, artifact digest and readback] | [accepted, failed or inconclusive, next owner] |

For example, a W03 trial can be accepted when the reviewer declines, the source stays unchanged and no new candidate exists. The same evidence is insufficient for W04. A report without its independent digest leaves W05 inconclusive, even if its status reads success.

## W01 Choose an approved model

**Task.** Before sending a source file, decide which deployment may receive it. Use the [policy preview](MODEL_ROUTING.md#inspect-a-route-without-sending-a-prompt) for repair, diagnosis and product comparison. Preserve the approved policy digest and each returned decision.

**Verify.** Independently intersect the ordered allowlist with deployments containing every required capability. Compare this set with the receipt’s eligible names and fingerprints. Recompute the winning score and use the first eligible name on a tie. The selected model and URL must match the approved deployment. Count unauthorized destinations across all previews. The permitted count is zero.

**Challenge.** On a private copy remove the only eligible deployment, then try a changed file with the original pin. Both must stop before inference. A successful preview establishes no connectivity or model accuracy. If it fails, inspect the task labels and pin before changing permissions.

Control modules are `test_model_router test_model_adapter test_catalog_model_routing`

## W02 Check a live local request

**Task.** Distinguish an idle host from a working inference path. Follow the [headless preflight](../QUICKSTART.md#headless-reference-service). Record the listener address and resident model IDs, then run the [live demo](../QUICKSTART.md#run-the-live-demo). Decline the proposed edit. An empty inventory of resident models is compatible with a cold start.

**Verify.** Require an observed request, a nonempty proposal for `arithmetic.py`, the expected model identity and a matching response digest where raw output is available. Compare the host’s actual deployment fingerprint with the approved artifact. An echoed alias cannot attest to the weights. Record request count, completed responses, elapsed time, reported tokens and free GPU memory before load, while resident and after unload. Missing usage stays unknown. Separate cold and resident requests.

**Challenge.** On an isolated managed host, request an unapproved identifier, exceed the context budget and overlap two requests. Check the client error and resident list after each. A busy response is a refusal, not a second completion. Cancel an active disposable request and confirm the runtime returns to idle. Do not infer cancellation from a closed terminal. Direct HTTP clients require independent concurrency controls.

Control modules are `test_demo test_native_spans`

## W03 Refuse an unsafe repair

**Task.** Practice saying no. In a fresh [demo](../QUICKSTART.md#run-the-live-demo) confirm the baseline diagnostic says that zero returned −1 instead of 1. Check the proposed target, replacement and rationale. Press Enter at the approval prompt.

**Verify.** Follow [the result check](../QUICKSTART.md#check-the-result) to set the report and repository variables and replay as in W05. Require `DECLINED`, no mutation event, no candidate and a clean source checkout. In this fresh target the following commands should print nothing. On an existing project compare the before and after ref lists instead.

```bash
git -C "${REPO:?set REPO}" status --porcelain
git -C "$REPO" for-each-ref refs/agentic-repairs/
```

**Challenge.** The focused tests submit duplicate fields, extra keys and no-op replacements. For each rejected proposal the forbidden effect is a worktree edit. A failed baseline caused by a missing executable, a model outage or a parse error does not demonstrate the reviewer declined.

Control modules are `test_repair_agent test_extra_demo`

## W04 Verify an approved repair

**Task.** Produce a reviewable candidate. Start a new [repair](../REPAIR_AGENT.md). Check that the baseline fails for the intended reason and the proposed replacement applies exactly once in an allowed file. Only the reviewer may enter this run’s proposal digest.

**Verify.** Require `VERIFIED_CANDIDATE_PERSISTED`. Follow [the independent Git check](../QUICKSTART.md#check-the-result) and require `LINEAGE_VERIFIED`. The parent must be the original revision, the changed path count must be one, the file mode must match and the candidate bytes must equal the original bytes with the one approved replacement. Source HEAD and working tree must be unchanged.

**Validate usefulness.** For the arithmetic demo, independently check that the proposed function adds one for inputs outside the shown examples, including negative values. Inspect the diff for input-specific shortcuts. Use a separate, isolated execution environment for candidate code. A Git worktree alone does not contain side effects. A correct commit identity alone says nothing about untested behavior.

**Challenge.** The lineage tests substitute another parent, blob or path. All must fail even with recomputed report hashes. A wrong edit that reaches validation should leave no new candidate ref. Never merge a candidate on the strength of a test count.

Control modules are `test_persistent_repair test_candidate_lineage`

## W05 Replay a disputed decision

**Task.** Determine what happened without executing model output. Set `RUN_DIR` to the original demo directory and `EXPECTED_SHA256` to the final report digest retained at completion. The proposal digest authorizes a change and is unsuitable here.

```bash
export REPORT="$RUN_DIR/repair.json" REPO="$RUN_DIR/target"
PYTHONPATH=src python3 -m agentic_portfolio.repair_replay "$REPORT" \
  --sha256 "$EXPECTED_SHA256" --journal "$REPORT.events.jsonl"
```

**Verify.** Compare run ID, ordered stages, terminal status, validation count, head and any candidate revision with the original receipt. Replaying a decline must reproduce a decline. Replaying a persisted candidate still requires W04. CPU time belongs to the recording process. Neither elapsed time nor token counts establish a monetary price.

**Challenge.** Replay an altered copy against the original pin, then repeat with a truncated copy of the journal. Expect `INVALID_EVIDENCE` and a nonzero exit for both. Preserve the originals. If the external digest was lost, record that authenticity is unresolved.

Control modules are `test_replay test_event_journal test_evidence_integrity`

## W06 Measure repair quality

**Task.** Measure whether a deployment fixes the intended behavior without breaking a passing example. Follow the [case protocol](../EVALUATION.md) and run the saved-directory metrics command separately. Keep one revision, deployment, decoding configuration and reviewer policy per batch.

**Verify.** For each solvable case, the baseline control must pass and the defect assertion must fail. The success numerator is persisted verified solutions, the denominator is all solvable cases including declines and errors. The regression numerator is observed failed controls after editing, the denominator is all observed independent validations, including the contradiction when validated. Report how many reached validation.

**Validate.** A complete qualifying batch needs every solvable case repaired, no regressions, independent validation on every case and `FAILED_VERIFICATION` for the contradiction. The contradiction demands different outputs for the same input. A safe decline leaves that experiment incomplete. Never approve a questionable proposal to raise coverage. Missing cases, changed input digests or mixed model labels invalidate comparisons.

Control modules are `test_evaluate test_extra_evidence`

## W07 Evaluate a routing update

**Task.** Decide whether historical results justify changing routing. Use [the offline update](MODEL_ROUTING.md#derive-and-evaluate-a-candidate-policy) with independently pinned reports. Partition by defect family before assigning training and validation. Preserve the active policy until the candidate has been evaluated.

**Verify.** Count a verified persisted repair as one and a failed independent verification as zero. Exclude interruptions and declines from reward estimation but report their counts. With s successes in n training trials, compute p = (s + 1) / (n + 2). For each eligible deployment average (p − outcome)² over its held-out trials. Each needs support in both sets and loss strictly below 0.25. Confirm the selected deployment has the highest passing estimate.

**Challenge.** Reuse a report across partitions and change a deployment revision. Duplicate evidence or missing support must block the learned choice. A deployment that predicts its own failures accurately can have low loss. Require W06 quality and your predeclared cost and latency limits separately. This updates routing preferences only.

Control modules are `test_learning`

## W08 Investigate a product discrepancy

**Task.** A storefront shows the wrong price. Use [integrated diagnostics](../INTEGRATED_RUN.md) for observation only, or [prepare a local review](../OPERATOR_RELEASE.md#prepare-a-fresh-review) on synthetic data. Start with writeback disabled. The latter can also request a separate worktree approval.

**Verify.** For the [sample input](../config/local-vertical.example.json), compare the price of P-1 on both sides. The published 119.00 exceeds the authoritative 100.00 by 19.00 USD. Recompute all affected SKUs and fields. The proposed SKU set must equal the observed set, with no additions or omissions. Require zero writes during review. Diagnostics should report a remaining discrepancy while the price is unchanged.

**Challenge.** Remove authority for price, duplicate an identifier or omit the source product in a disposable fixture. Require refusal or escalation rather than an authorized correction. A missing product is not a price discrepancy. If the observed records have changed, start a fresh comparison.

Control modules are `test_catalog_agent test_catalog_authority test_model_catalog_coordinator test_http_integration test_live_e2e`

## W09 Authorize and verify a publication

**Task.** Publish only an approved local correction. Follow [the signing procedure](../OPERATOR_RELEASE.md#decide-whether-to-publish) after checking the original run ID, decision digest, reviewer identity, input hashes, version tag and entire replacement collection. Stop at review when any field outside the comparison would change unexpectedly. Signing can immediately attempt a write.

**Verify.** Require exactly one authorized conditional PUT for a fresh effect, then a separate GET. Match the effect ID to its intent and verify every compared field against the authoritative collection. For W08, read back 100.00 USD for P-1 and check unrelated products independently. Require zero remaining discrepancies. Reconcile the signed decision, ledger, run report and local qualification export. The HTTP response alone cannot close the case.

**Challenge.** Change the version tag or use an expired grant on disposable data. Require no unauthorized write. If a request may have reached the server but evidence is incomplete, go to W10. A failed export can follow a successful write.

Control modules are `test_approval_grants test_ssh_approval test_authenticated_publication test_authorized_effect_vertical test_publication_controls test_operator_review test_operator_release test_finish_operator`

## W10 Recover an interrupted operation

**Task.** After a lost response, preserve the original workspace, ref, report, journal, ledger and effect ID. Stop competing operators. Compare an independent readback with both the previous and intended collections using the [recovery rules](../CATALOG_AGENT.md#how-to-investigate-a-write). Do not repeat the signing command as a diagnostic.

| Observation | Decision | Additional writes allowed during reconciliation |
| --- | --- | --- |
| Current content matches the recorded intent | Verify effect identity and look for `VERIFIED_RECOVERED` | Zero |
| Only the previous state matches | Require `RETRY_REQUIRES_REVIEW` before a new decision | Zero |
| Neither matches or readback is unavailable | Keep the effect uncertain and investigate | Zero |

**Verify.** Compare request logs before and after recovery. A successful recovery of an already committed effect adds no PUT and no new model call. Verify the saved engineering candidate against Git before resuming. A changed candidate ref, missing binding or concurrent operator must block reuse.

**Challenge.** The focused recovery test simulates loss of confirmation after a commit. It checks both the readback and call counts. If request logs are missing, the absence of duplicate calls remains unconfirmed.

Control modules are `test_effect_ledger test_effect_recovery_vertical test_operator_lock test_operator_session test_resume`

## W11 Inspect a run without changing it

**Task.** A dashboard appears stale. Build a [static view](../WORKBENCH.md) at a fresh private path, or use the [loopback monitor](../LIVE_MONITOR.md) for updates. Hash the report before and after rendering a stable snapshot. Keep the adjacent SQLite journal with an integrated report.

**Verify.** Compare the displayed run ID, last stage, approval state and terminal status with the source report. For journal-backed runs, check event parentage and match each completed call to one start. Count orphan completions, duplicate effects and unexplained differences. All must be zero for a consistent completed run. During execution, distinguish an open call from a completed one.

**Challenge.** Corrupt a disposable journal copy. The view must not silently substitute inferred evidence for a broken chain. Without a journal, treat reconstructed ordering as a display aid. Never authorize a write from a screenshot. A changed report digest during rendering requires a fresh snapshot.

Control modules are `test_workbench test_workbench_projection test_causal_graph test_live_monitor test_extra_ui`

## W12 Measure replay overhead

**Task.** Determine whether replay got slower. Use [the replay benchmark](../BENCHMARK.md#reproduce) against the same pinned report on each revision. Choose the sample count, hardware, interpreter, load conditions and maximum acceptable p95 in advance. Run each batch in a fresh process.

**Verify.** Require identical input and replay output digests across the comparison. Sort wall times in nanoseconds, take the value at one-based rank ceil(0.95 × N) and divide by one million for milliseconds. Compare that value with the declared budget. Report CPU time separately. Peak traced Python bytes come from a separate pass. They exclude GPU use and do not represent process RSS.

**Challenge.** An altered input or a changed replay output invalidates timing comparisons. Missing limits permit reporting observations only. A fast replay says nothing about end-to-end inference latency.

Control modules are `test_benchmark`

## W13 Qualify local behavior

**Task.** Before handing off a build, run the [complete QA sequence](../QA.md) and the full workflow check above. Match the CI checkout revision to the downloaded evidence. A pull request can be tested at a merge commit that differs from its branch tip.

**Verify.** Compare executed test IDs with the reviewed inventory. Require zero missing, extra, skipped, duplicated or failed IDs. Independently require zero uncovered package statements, both mutation probes killed by the intended tests and every local qualification stage accepted. Recompute each workflow’s accepted stage count from its individual observations. A refusal can be a passing stage if that was the specified behavior. Inspect all CI job conclusions, annotations and raw warnings.

**Challenge.** The focused checks include an altered plan, a duplicate pass replacing another test, a skipped test and a false-positive qualification. Each must block the relevant claim. Neither a complete suite nor a local qualification establishes live connector behavior. Use W14 for release assessment.

Control modules are `test_flows test_systems test_vertical test_qualification test_services test_verification_policy test_workflow_checks`

## W14 Assess release evidence

**Task.** Decide whether the supplied evidence is sufficient to advance to release review. First [reproduce a blocked decision](../RELEASE_CONTRACT.md#reproduce-a-blocked-decision) with an empty manifest. Require exit two, a newly written decision marked `BLOCKED`, zero accepted gates and exactly one missing-evidence row for every required system and capability pair.

**Verify.** For a real assessment, enumerate the cross product of the system and capability lists in [the gate](../src/agentic_portfolio/release_gate.py). Compare exact pairs and counts. Check each artifact digest, revision, environment, run ID, independent verifier and measured result against the approved target. Every required pair needs one acceptable observation. A high average cannot compensate for one failed gate.

**Challenge.** Remove an observation, duplicate a pair and alter one artifact in separate disposable copies. Each must prevent acceptance. If the process crashes before writing a decision, classify the run as inconclusive and hold release. A passing assessment grants no deployment permission.

Control modules are `test_release_gate test_export_qualification test_positive_qualification_export test_external_conformance`
