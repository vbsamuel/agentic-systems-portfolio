# Developer and operator guides

New to the repository? Run the [offline check](QUICKSTART.md#check-the-repair-controls-offline) first. If a command stops, use the [symptom guide](TROUBLESHOOTING.md). The [workflow directory](docs/WORKFLOWS.md) pairs each operator decision with its acceptance checks.

## Repair and review

| Goal | Guide |
| --- | --- |
| Review a proposal on disposable data | [Quickstart](QUICKSTART.md) |
| Choose a provider, inspect a route or evaluate policy changes | [Model routing](docs/MODEL_ROUTING.md) |
| Configure a target repository and validator | [Repair configuration](REPAIR_AGENT.md) |
| Check approval, state transitions, replay and Git lineage | [Execution and evidence](SERVICE_MODEL.md) |
| Render a saved report or watch a running job | [Offline workbench](WORKBENCH.md) · [Live monitor](LIVE_MONITOR.md) |

## Develop and test

| Goal | Guide |
| --- | --- |
| Find the owner of a service or trace a dependency | [Service contracts](contracts/README.md) |
| Change a module or add a test | [Coding standard](CODING_STANDARD.md) |
| Reproduce CI and inspect receipts | [QA](QA.md) |
| Compare live repair outcomes | [Model evaluation](EVALUATION.md) |
| Measure elapsed time, CPU and allocations during replay | [Benchmark](BENCHMARK.md) |
| Review permissions and evidence requirements | [Trust boundaries](BOUNDARIES.md) · [Provenance](PROVENANCE.md) · [License](LICENSE) |

## Product data and publication

A Git repair and an HTTP write require separate decisions. Start with diagnostics if you only need to identify a discrepancy.

| Goal | Guide |
| --- | --- |
| Compare products without a write | [Integrated diagnostics](INTEGRATED_RUN.md) |
| Review which fields and products a correction replaces | [Catalog decisions](CATALOG_AGENT.md) |
| Trace the coordinator and recover after interruption | [Run state and recovery](LIVE_E2E.md) |
| Exercise an authorized local write on synthetic data | [Operator procedure](OPERATOR_RELEASE.md) |
| Determine whether evidence supports release review | [Release contract](RELEASE_CONTRACT.md) |
