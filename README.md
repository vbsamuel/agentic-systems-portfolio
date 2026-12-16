# Bounded defect repair

[![Verify](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml/badge.svg)](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml)

A test turns green after an AI-generated edit. Did the edit fix the defect, change the test or run against stale code?

This Python project gives a reviewer a way to investigate. It reproduces a failure in a detached Git worktree, asks a model for a single-file replacement and waits for a person to approve the exact proposal. It runs the same validation command again with a fresh Python bytecode cache. If validation and scope checks pass, it saves a Git commit under a separate ref. The developer decides whether to merge.

```mermaid
flowchart TD
  A[Clean target repository] --> B[Run the baseline in a worktree]
  B -->|Already passes| X[Stop without a candidate]
  B -->|Fails| C[Request and check a proposed edit]
  C -->|Rejected| X
  C -->|Valid| D{Reviewer approves the digest?}
  D -->|No| X
  D -->|Yes| E[Edit the allowed file and rerun validation]
  E -->|Failure or scope drift| X
  E -->|Checks pass| F[Save and read back the candidate ref]
  F --> G[Compare Git objects with the approved edit]
```

Use the [operator workflow guide](docs/WORKFLOWS.md) to select a use case, run its controls and decide what evidence would justify accepting the result.

## Try it

The [demo](src/agentic_portfolio/demo.py) creates a temporary repository where `increment(0)` returns `-1` instead of `1`. The model may edit `arithmetic.py`. The validator lives outside that allowlist.

The default deployment is headless Gemma 4 12B (`google/gemma-4-12b`) on the [loopback reference service](QUICKSTART.md#run-the-live-demo). Run from the repository root on a provisioned host.

```sh
PYTHONPATH=src python3 -m agentic_portfolio.demo
```

For an OpenAI-compatible endpoint such as a DeepSeek deployment, set `MODEL_URL` and `MODEL_NAME` together. Supply `MODEL_TOKEN` if required. A [deployment policy](docs/MODEL_ROUTING.md) selected by `MODEL_ROUTER` takes precedence for all model calls.

**No model available?** Run the [offline walkthrough](QUICKSTART.md#check-the-repair-controls-offline). It exercises real Git commits, worktrees and validation subprocesses using controlled proposals, including cases where the runner must refuse to save a candidate.

## What a reviewer can verify

| Question | Evidence and independent check |
| --- | --- |
| Did the intended assertion fail before the edit? | Read the baseline command, exit code and diagnostic output in `repair.json`. A broken environment can also produce a nonzero exit. |
| Was the same proposal approved and applied? | [Replay the report](SERVICE_MODEL.md#verify-an-actual-run) using the original file digest. Check the input and approval bindings. |
| What actually changed in Git? | [Reconstruct the candidate](tools/verify_candidate.py) from the original blob and approved replacement. Compare it with the commit, tree, file mode and ref. |
| Would the tests catch a weakened rule? | Follow the [QA guide](QA.md) to run negative tests and deliberate changes to approval and edit checks. |
| How often does the model fix a defect? | The [evaluation protocol](EVALUATION.md) separates repair outcomes, regressions and a contradictory case. CI alone supplies no live-model success rate. |

## Where the guarantees end

The worktree shares Git metadata and the validator runs with the operator's privileges. Use a disposable environment without sensitive data. A passing test can miss a regression. A matching digest can identify the reviewed content without proving who reviewed it. See the [trust boundaries](BOUNDARIES.md).

## Read the implementation

- [Repair API](REPAIR_AGENT.md) covers the input contract, proposal format, exit behavior and recovery.
- [Execution model](SERVICE_MODEL.md) traces decisions, state changes, resource measurements and evidence through the [service contracts](contracts/README.md).
- [Replay benchmark](BENCHMARK.md) measures the cost of checking retained evidence.
- [Additional workflows](APPENDIX.md) describe separate examples of controlled external effects.

## License

**Commercial use requires a paid license.** The repository is publicly viewable for evaluation. See the [license](LICENSE) for use restrictions and contact the [owner](https://github.com/vbsamuel) for permission. [Software and evidence provenance](PROVENANCE.md) explains what accompanies the code and how to interpret a run.
