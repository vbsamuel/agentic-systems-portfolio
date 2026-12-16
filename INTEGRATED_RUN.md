# Integrated diagnostics

The `agentic_portfolio.integrated_run` command asks a configured model to investigate validation output and observed product differences. It reads the channel again to check the observation. It cannot publish. Setting `approved_actions.catalog_writeback` to true raises an error before execution. Use the [signed workflow](OPERATOR_RELEASE.md) for publication and the [bounded repair runner](REPAIR_AGENT.md) for edits.

Configure an authorized private file with the model endpoint, engineering repository, validation argv and timeout, authenticated authoritative and published endpoints, and the engineering validation permission. If `MODEL_ROUTER` points to a [deployment policy](docs/MODEL_ROUTING.md), that policy determines the model route for both diagnostic tasks. The validation command runs under the caller's account. A read-only channel policy cannot contain its effects on the host. Keep credentials and reports outside version control.

```sh
PYTHONPATH=src python3 -m agentic_portfolio.integrated_run \
  --config "$PRIVATE_CONFIG" --output artifacts/integrated-run.json
```

A clean validation and matching observations describe this run only. No new release or customer deployment is authorized.
