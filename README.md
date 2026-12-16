# Bounded defect repair

[![Verify main](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml?query=branch%3Amain)

Reproduce a failing test, review one model-proposed edit and inspect the resulting Git commit before deciding whether to merge it.

You choose the allowed files and the test command. The Python runner reproduces the failure in a detached Git worktree and requests a single replacement in one file. A person approves the exact replacement. The runner repeats the command with a fresh Python bytecode cache and checks the diff. On success, it saves a commit under `refs/agentic-repairs/`. Your branch stays at its original commit.

[Quickstart](QUICKSTART.md) · [Troubleshooting](TROUBLESHOOTING.md) · [Operator workflows](docs/WORKFLOWS.md) · [Developer and QA guides](APPENDIX.md)

## Run the offline check

From a clean, [authorized checkout](LICENSE) on Linux or Ubuntu under WSL2, use Git and Python 3.12. This check requires no model, credentials or package installation.

```bash
PYTHONPATH=src PYTHONWARNINGS=error python3 -m tools.verify_workflows --run W04
```

The tests create temporary Git repositories, supply controlled edits and run real validators. They also challenge the verifier with a substituted commit parent, changed file and unexpected path. Look for exit code zero and a JSON receipt containing `W04` and its passing test IDs. Test progress goes to stderr.

## Try a real proposal

The [live demo](QUICKSTART.md#run-the-live-demo) creates a disposable repository with this defect in `arithmetic.py`.

```python
def increment(x):
    return x - 1
```

The validator expects `increment(0)` to return `1`. Only `arithmetic.py` is editable. At the prompt, press **Enter** to decline or paste the proposal digest to authorize that edit. A decline leaves a replayable report. An approved edit still has to pass validation.

The default model is Gemma 4 12B on a headless loopback service. [Check the destination](QUICKSTART.md#choose-the-model-route) before sending source or diagnostics. A linked worktree shares Git metadata, and the validator runs with your permissions. Use an isolated environment for untrusted code.

## Inspect the result

| Question | Where to look |
| --- | --- |
| Did the intended assertion fail? | Read the baseline command, exit code and diagnostic in [the repair report](REPAIR_AGENT.md#choose-the-acceptance-test). |
| What did the reviewer approve? | [Replay the report and journal](QUICKSTART.md#check-the-result) using the final report digest. |
| Does the commit contain exactly that change? | [Verify the candidate](QUICKSTART.md#inspect-a-persisted-candidate) against the original Git objects. |
| How often does a model solve the defect without breaking other behavior? | [Evaluate a deployment](EVALUATION.md) with solvable cases and a contradictory control. |
| Which checks ran for this revision? | [Inspect the CI receipts](QA.md#read-the-ci-artifacts) and the [workflow map](docs/WORKFLOWS.md). |

For an existing project, start with [the repair configuration](REPAIR_AGENT.md#configure-the-run). For implementation details, follow the [execution flow](SERVICE_MODEL.md) and [service contracts](contracts/README.md).

## License

The source and documentation are publicly viewable for evaluation. [Use requires authorization under the license](LICENSE). Commercial use requires a separate paid agreement with the [repository owner](https://github.com/vbsamuel). See [provenance](PROVENANCE.md) for third-party dependencies and how to attribute results.
