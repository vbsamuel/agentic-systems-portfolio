# Service execution and evidence

Start with the [service inventory](contracts/services.json), [contract conventions](contracts/README.md) and [CI checker](tools/check_services.py). Each internal module has a designated owner, operation and review entry. The public surface lists other callable helpers. These are logical boundaries within the Python package. They do not imply separately deployed network services. Git, the validation process, the optional host admission client, the model endpoint, the product endpoint, SQLite, OpenSSH and the OS lock facility have separate external contracts.

## Control and information flow

```mermaid
flowchart LR
  Operator -->|repository, allowed files, argv| Repair
  Repair -->|base commit| Git
  Git -->|detached checkout| Validator
  Validator -->|exit and diagnostics| Repair
  Repair -->|task and deployment settings| Router
  Router -->|selected endpoint| Adapter
  Repair -->|selected source and failure| Adapter
  Adapter -->|direct HTTP| Model
  Adapter -->|managed loopback| Client
  Client --> Model
  Model -->|completion| Adapter
  Adapter -->|untrusted JSON| Repair
  Repair -->|proposal and digest| Operator
  Operator -->|matching digest| Repair
  Repair -->|bounded replacement| Worktree
  Worktree -->|same argv, new cache| Validator
  Repair -->|validated tree, parent and ref| Git
  Repair -->|events and counters| Report
  Report -->|pinned bytes| Replay
  Git -->|commit, blobs, diff| Readback
  Replay -->|verified decision history| Readback
```

The model proposes. The reviewer grants permission for the specific edit. The runner owns the Git mutation. Replay has no permission to perform that mutation. The Git verifier independently observes the result. Outside repair, the signed publication coordinator owns the publication decision. The diagnostic runner rejects requests to publish before any model, validation or HTTP call.

| Stage | Decision and state change | Observation or stop |
| --- | --- | --- |
| Admission | Check repository, deadline, paths and argument vector. Pin the base. | Reject dirty input. Create the worktree only for admitted input. |
| Baseline | Run the selected validator in isolation. | A zero exit blocks repair. Investigate nonzero exits for environmental faults. |
| Request | Capture source fingerprints, prompt length and digest, endpoint and settings digests. | A request intent cannot establish delivery. A provider failure stops the run. |
| Proposal | Parse the contract, bind the input chain head, verify the path and unique precondition. | Reject malformed, ambiguous or unchanged edits. A preview stops before approval. |
| Approval | Compare the reviewer response to the invocation-specific digest. | Decline or mismatch stops mutation. The callback is a trusted boundary. |
| Mutation | Recheck the repository and bytes, apply the replacement and stage only the reviewed path. | Record the tree and diff. Unexpected paths block the candidate. |
| Validation | Use the same command with a new bytecode cache. Recheck the index, working files, HEAD and source. | A failed check cannot produce a candidate ref. |
| Persistence | Create the commit object. Record intent before creating the ref. Read the ref back. | An interrupted write requires inspection. An existing ref cannot be overwritten. |
| Resume | Compare the original report, verified journal anchor, runtime, validation policy, clean source and Git identities. | Reject unbound legacy success labels, drift and altered evidence. Never rerun the model as a substitute for verification. |

## Decision and integrity model

For the [repair runner](src/agentic_portfolio/repair_agent.py), let B be the baseline exit code, V the candidate exit code, p the selected path, A the allowed set, D the changed paths, and g the reviewed digest. Necessary conditions for persistence are

```text
B != 0  AND  p in A  AND  occurrences(old, file) = 1
AND  approved = g  AND  D = {p}  AND  V = 0
AND  unchanged(staged_tree, source_HEAD, source_checkout)
AND  readback(ref) = candidate_commit
```

The [Git verifier](tools/verify_candidate.py) independently hashes Git objects, checks the sole parent, tree, mode and changed paths, and reconstructs the exact new bytes from the original blob. A successful check establishes the specified observations. It cannot establish correctness beyond the selected tests, the adequacy of the oracle or safe execution of arbitrary code.

For event i, the predecessor is the run ID for the first event and the prior event hash thereafter. The event hash is SHA-256 over the event without its hash field, including the predecessor and ordinal. Canonical encoding uses compact, key-sorted JSON with ASCII escaping and no nonfinite numbers. The approval digest binds the request chain head, run ID, runtime, repository, revision, allowable paths, command, timeout and proposal. The report seal covers all fields except the seal itself. The external file digest covers the exact serialized bytes, including whitespace.

The [reducer](src/agentic_portfolio/repair_replay.py) consumes an ordered prefix of the declared stages and checks its terminal state. For the same accepted input and reducer version the canonical summary must be identical. Fresh runs vary with UUIDs, clocks, model behavior, host scheduling, Git metadata and external state. Digests cannot authenticate the reviewer or protect a report when an attacker can replace the trusted digest too.

## Verify an actual run

Run the [demo](QUICKSTART.md) or [repair command](REPAIR_AGENT.md). Keep the printed SHA-256 in a separate trusted location. Set REPORT to the saved report, EXPECTED_SHA256 to that recorded digest, and REPO to the original target repository. Run these commands from the portfolio root.

```sh
export PYTHONPATH=src
python3 -m agentic_portfolio.repair_replay "$REPORT" --sha256 "$EXPECTED_SHA256" --journal "$REPORT.events.jsonl"
```

A successful replay command means the recorded history checks out. Read the returned status to distinguish failure, preview, decline and verified candidate. For a persisted candidate only, run

```sh
python3 -m tools.verify_candidate "$REPORT" --sha256 "$EXPECTED_SHA256" --repository "$REPO"
```

Reports contain private paths, source and diagnostic output. The standalone CLI creates exclusive report and sidecar files with restricted permissions on POSIX. It flushes and synchronizes each checkpoint, the final report and then a terminal record. An incomplete file, missing terminal record or digest discrepancy blocks joint verification. If the last checkpoint is a persistence intent, inspect the named ref before taking action. Do not infer rollback from a timeout. File synchronization alone cannot guarantee directory persistence, device survival or protection against a malicious local writer. Embedded callers own their persistence. The integrated coordinator uses its SQLite event journal for resume.

## Resource accounting and usefulness

Elapsed time uses a monotonic clock. Process CPU excludes child processes and remote work. Per-event intervals are disjoint. Their sum must not exceed the corresponding total. Residual time covers setup or teardown outside those intervals. Elapsed measurements include reviewer wait. Prompt and response sizes count UTF-8 content bytes, excluding transport framing. Token totals come from reported usage. Unknown cost and unavailable token counts remain null.

For serialized size S, hashing is linear in bytes after encoding. Sorting a mapping of k keys adds O(k log k) comparisons. Replay retains the report and temporary encodings in memory. The [benchmark](BENCHMARK.md) measures actual replay latency, CPU and traced allocation independently. Compare equivalent input distributions before claiming improvement. A fast failed replay says nothing about inference speed.

Measure usefulness with the [evaluation protocol](EVALUATION.md). Keep successful repairs, failed attempts, regressions and the contradictory control separate. Report a repair rate only for an identified workload with reproducible input and independently checked results. No economic benefit follows from coverage or elapsed time alone.
