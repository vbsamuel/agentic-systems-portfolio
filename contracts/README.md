# Service contracts

Start with [the inventory](services.json). Each key under `modules` names a source file in [the package](../src/agentic_portfolio). Each key under `external` identifies a host or remote dependency. The owner is the component responsible for the operation. A contract designates a single review entry point. The `surface` lists additional public functions, classes and methods that callers can reach. An executable module exposes `main` through its CLI guard. The package initializer has only an import entry.

## Trace a repair

Follow `demo` to `repair_agent.execute`. A failed baseline permits a model request through `integrated_run.invoke_model`. Inspect `model_router` for deployment selection and `model_adapter` for dispatch. The default loopback URL can use the external `local_chat` client. Other HTTP requests use `model_http`. See [local admission](../docs/MODEL_ROUTING.md#local-admission) for the wire contract. The response proposes a change. Approval binds the reviewed proposal before the edit. Validation runs through the configured test process with host permissions. Check the recorded diff, independent result and Git ref before deciding whether to retain a candidate. Inspect unresolved worktrees or refs after interruption. Never infer a rollback from an exception.

Use [repair replay](../src/agentic_portfolio/repair_replay.py) with a separately trusted file digest. Compare the recorded decision, event order and resource observations with the saved journal when available. Missing token usage and unknown cost remain unknown. Replay checks saved evidence. A reviewer still needs fresh validation to establish current behavior.

For catalog operations, follow `catalog_agent` to `http_integration` and `effect_ledger`. A missing write response leaves the external outcome uncertain. Use the ledger and independent readback to decide whether a repeat operation is safe.

## Reading a record

| Fields | What to inspect |
| --- | --- |
| `owner`, `job`, `entry`, `exit` | Responsibility, intended operation, review entry and observable result |
| `ingress`, `transition`, `mutation` | Input, decision order and possible effects including delegated work |
| `observation`, `recovery` | Evidence available to a reviewer and next action after uncertainty |
| `imports`, `libraries`, `external` | Direct package edges, other Python imports and direct service adapters. Follow imported modules for transitive effects. |
| `tests` | Test files relative to the tests directory. Consult the matching run receipt for execution results. |

## Check and change the inventory

Run from the repository root.

```sh
python3 -m tools.check_services
PYTHONPATH=src python3 -m unittest discover -s tests -p test_services.py
```

The [checker](../tools/check_services.py) parses source without importing the package or calling external services. It checks module membership, static imports, public symbol names, standard CLI guards, known direct adapter calls, contract fields and test file links. It scans the package and holds one module syntax tree at a time alongside the inventory. It reads no private runtime configuration.

For a change, inspect the diff and update the affected contract together with its callers, tests and recovery instructions. Use `inspect_module(path)` to compare the derived fields. Review the meaning of each change before accepting it. Extend the adapter classifier and [negative tests](../tests/test_services.py) for new service mechanisms.

Static imports include conditional paths on other platforms. They describe possible connections. The checker does not resolve dynamic imports, prove call order or inspect endpoint implementations. Adapter classification depends on the package's current call syntax and names. Review aliases, new transports, data handling, resource limits, permissions and rollback manually. A matching inventory alone cannot qualify an environment or authorize a mutation.
