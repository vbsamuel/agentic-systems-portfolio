# Integrated diagnostics

The `agentic_portfolio.integrated_run` command asks a configured model to investigate validation output and observed product differences. It reads the channel again to check the observation. It cannot publish. Setting `approved_actions.catalog_writeback` to true raises an error before execution. Use the [signed workflow](OPERATOR_RELEASE.md) for publication and the [bounded repair runner](REPAIR_AGENT.md) for edits.

Configure an authorized private file with the model endpoint, engineering repository, validation argv and timeout, authenticated authoritative and published endpoints, and the engineering validation permission. If `MODEL_ROUTER` points to a [deployment policy](docs/MODEL_ROUTING.md), that policy determines the model route for both diagnostic tasks. The validation command runs under the caller's account. A read-only channel policy cannot contain its effects on the host. Keep credentials and reports outside version control.

Set `PRIVATE_CONFIG` to a JSON file outside the checkout. These are the fields read by [the diagnostic command](src/agentic_portfolio/integrated_run.py).

| Field | Value |
| --- | --- |
| `model_endpoint` | Use the [repair example](REPAIR_AGENT.md#configure-the-run) as a starting point. Use a diagnostic system prompt for both requests. |
| `engineering.repository` | Absolute path to the trusted Git checkout. The validator runs **in this directory**. |
| `engineering.validation_command` and `engineering.timeout_seconds` | Command argument array and timeout per invocation. Inspect the command for writes before running. |
| `catalog.authoritative` and `catalog.published` | Each [endpoint](src/agentic_portfolio/http_integration.py) requires a URL and a nonempty bearer token. Supply `url`, `token` and optionally `timeout_seconds`. |
| `approved_actions` | Set `catalog_writeback` to false. Set `engineering_validation` to true only if a second validation run is authorized. The initial check runs regardless. |

```sh
DIAGNOSTICS=$(mktemp -d)
PYTHONPATH=src python3 -m agentic_portfolio.integrated_run \
  --config "${PRIVATE_CONFIG:?set PRIVATE_CONFIG}" --output "$DIAGNOSTICS/run.json"
```

On `FAILED`, inspect `error` in the private report. On `BLOCKED`, inspect `engineering.initial_exit_code`, both revisions and the independent validation. The engineering status stays blocked if the second validation was not authorized. Compare `catalog.initial_findings` and `catalog.remaining_findings` with the two channel reads. An initial discrepancy still blocks the result even if it disappears on the second read. Use [the coordinator](LIVE_E2E.md) when you need a reviewable correction.
