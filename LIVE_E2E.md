# Coordinating repair and publication

The [coordinator](src/agentic_portfolio/live_e2e.py) runs the engineering check first. A verified Git candidate lets the workflow proceed to product comparison. Only a separate authorization can permit a write to the publishing endpoint. If that write fails, the Git ref remains available for inspection.

Use the [local operator procedure](OPERATOR_RELEASE.md) to exercise the workflow with a disposable service. Use [diagnostics](INTEGRATED_RUN.md) for investigation without publication.

## Trace a run

For an output named `run.json`, the coordinator uses companion files in the same directory. Preserve the directory and original repository when investigating a failure.

| Location | Question it answers | Limitation |
| --- | --- | --- |
| `run.json` | Which stage finished, what did it return and which operation is blocked? | A snapshot can lag a committed operation. Check its run ID and journal. |
| `run.events.sqlite3` | Which events and parent relationships were recorded in order? | A matching hash chain alone cannot exclude replacement of the entire file. |
| `run.effects.sqlite3` | Was a publication intent prepared, verified or left uncertain? | Created on the publication path. An intent alone cannot establish what the server committed. |
| Target repository | Does the saved candidate ref still point to the recorded commit? | The ref establishes availability. Inspect the commit and diff to assess its contents. |

When a response is lost after a write, follow [the readback procedure](docs/WORKFLOWS.md#w10-recover-an-interrupted-operation) before retrying.

The repair attempt has its own identity inside `engineering`. Use the outer run ID to correlate publication authorization and the journal. Use the nested proposal digest for the engineering edit. Neither is interchangeable with the decision digest used for signing.

## Diagnose a blocked run

- **`BLOCKED_ENGINEERING`** means the repair did not return a persisted candidate. Inspect the nested status and validation output before investigating downstream systems.
- **`BLOCKED_CATALOG`** can mean a legitimate decision awaits review. It can also mean escalation, a source change or an unverified effect. Inspect the [decision and effect states](CATALOG_AGENT.md) before taking any action.
- **`FAILED`** means the command encountered an exception. Identify the last confirmed event and check the external state. An exception is insufficient evidence that nothing changed.
- **`PASS`** describes the configured run. A read-only comparison of already matching data can pass without a write. To claim a correction, inspect the write or recovery evidence and subsequent readback.

## Resume without repeating the repair

When resuming an existing report, the coordinator compares the target HEAD, clean status and candidate ref to the saved values. It replays the nested repair, checks the original integrity value against the journal and compares the runtime, target path, allowlist, validation arguments and timeout. A changed interpreter or package can invalidate reuse even when the ref survives.

Check that the original report exists before invoking a resume path. The coordinator can start a fresh attempt if the output is absent. Never recreate a lost authorization from a screenshot or an isolated status field.

**Reproduce the boundaries** with these tests from a clean checkout. The first exercises real Git and local HTTP effects with controlled model and review inputs. The others challenge reuse and recovery after an uncertain write.

```sh
PYTHONPATH=src:tests python3 -m unittest -v test_vertical test_resume test_effect_recovery_vertical
```
