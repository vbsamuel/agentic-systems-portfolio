# Bounded defect repair

[![Verify](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml/badge.svg?branch=codex%2Fflagship-readiness)](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml?query=branch%3Acodex%2Fflagship-readiness)

A generated patch can look convincing while leaving a defect in place. What should a reviewer see before accepting it?

This Python reference implementation asks a model for a narrow edit, shows the proposed change to an operator and reruns a developer-selected check in a disposable Git worktree. A successful run leaves a Git ref for review. Merge and deployment remain separate decisions.

```mermaid
flowchart LR
  A[Clean repository] --> B[Reproduce failure]
  B --> C[Request proposal]
  C --> D[Check path and text]
  D --> E{Operator approves digest?}
  E -->|Yes| F[Edit in worktree]
  E -->|No| G[Stop]
  F --> H{Validation and scope checks pass?}
  H -->|Yes| I[Save candidate ref]
  H -->|No| G
```

## Run the demo

For authorized evaluators on Linux with Git, Python and a running local OpenAI-compatible chat server. Set `MODEL_URL` to the full chat completions URL and `MODEL_NAME` to the loaded model ID. [Setup and recovery](QUICKSTART.md).

```sh
PYTHONPATH=src python3 -m agentic_portfolio.demo
```

Review the proposed edit before entering its digest. A missing endpoint blocks the demonstration. The sample project is synthetic. Inference requires an actual model.

## Evidence to inspect

| Question | Check |
| --- | --- |
| Did the original check fail and the candidate pass? | Compare the demo's baseline and validation outputs. Inspect the saved ref with Git in the demo repository. |
| Do the controls reject invalid inputs? | Run `PYTHONPATH=src python3 -m unittest discover -s tests -v` and inspect the [tests](tests/). |
| Did this revision pass automation? | Open the [workflow runs](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml) and match the commit to `git rev-parse HEAD`. Inspect coverage and qualification artifacts. |
| How often does the model repair defects? | No measured rate claimed. See the [evaluation method](EVALUATION.md). |

## Boundary

Worktree isolation keeps ordinary edits out of the source checkout. The subprocess still runs under the operator's account. Use a disposable environment without credentials and review the validation command and tests. A passing check establishes only what that check exercises. [Threats and residual risks](BOUNDARIES.md).

## Architecture

[Service map and decision flow](SERVICE_MODEL.md) | [Contracts](contracts/README.md) | [Engineering rules](CODING_STANDARD.md)

- [Demo](src/agentic_portfolio/demo.py) creates the sample repository.
- [Repair runner](src/agentic_portfolio/repair_agent.py) coordinates proposal validation, operator review, Git and subprocesses. [Repair details](REPAIR_AGENT.md).
- [Event journal](src/agentic_portfolio/event_journal.py), [approval grants](src/agentic_portfolio/approval_grants.py) and [release policy](src/agentic_portfolio/release_gate.py) are separate controls. A candidate ref alone grants no release authority.
- [Workbench](src/agentic_portfolio/workbench.py) presents recorded evidence for operator inspection.

## License

**Commercial use requires a paid license.** This repository is publicly viewable for evaluation. Except where applicable law permits otherwise, you need prior written authorization to run, modify, host or redistribute this software. For internal business use, customer deployments, hosted services or product integration, contact [vbsamuel](https://github.com/vbsamuel) to negotiate a paid commercial agreement before use. Please describe the intended deployment and organization without sharing confidential information. See [LICENSE](LICENSE). [Provenance](PROVENANCE.md).

[Appendix workflows and historical records](APPENDIX.md)
