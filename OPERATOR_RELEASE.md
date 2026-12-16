# Review a local publication

Use this procedure to exercise a repair and a catalog correction against synthetic data. It creates a Git repository and a SQLite-backed HTTP service on loopback. The service shuts down after each invocation. The workspace retains its data.

## Prepare a fresh review

From the repository root on Linux, create a private copy of the [example configuration](config/local-vertical.example.json). Review it before running the next block.

```bash
BASE="$(mktemp -d)/base.json"
cp config/local-vertical.example.json "$BASE"
printf 'Review %s\n' "$BASE"
```

The example uses the headless loopback service. For another server set its protocol, URL, model name and any required credential. Check the [deployment policy](docs/MODEL_ROUTING.md) if `MODEL_ROUTER` is set. It takes precedence for both the repair and the product comparison. Use only synthetic records and disposable local credentials. Keep catalog writeback disabled. Keep signing keys and sensitive files inaccessible to the validation process. A worktree alone cannot isolate host permissions.

```sh
RUN=$(mktemp -d)
PYTHONPATH=src python3 -m agentic_portfolio.operator_review \
  --base-config "${BASE:?review the private config first}" --workspace "$RUN/workspace" \
  --private-config "$RUN/runtime.json" --report "$RUN/run.json"
```

Inspect the failing test and proposed edit. Enter the displayed `proposal_digest` only to authorize that worktree edit. Press Enter to decline. The [review command](src/agentic_portfolio/operator_review.py) reports `READY` when a candidate persists and the catalog decision awaits approval. `BLOCKED_CATALOG` is the expected run state at that point.

## Decide whether to publish

If review stopped before `READY`, inspect [the coordinator state](LIVE_E2E.md#diagnose-a-blocked-run) and stop here. Otherwise inspect `run.json` and the [full replacement scope](CATALOG_AGENT.md). Compare the candidate revision, findings, policy, run ID and decision digest with the intended change. If anything is unclear, stop and retain the run directory.

**The following command signs and attempts a local write.** Run only after approval, with the saved files protected against changes. Provide a reviewer principal in `REVIEWER`, an OpenSSH signing key path in `KEY` and an independently trusted allowed-signers file in `SIGNERS`. The principal must match the public key entry. The [signature verifier](src/agentic_portfolio/ssh_approval.py) uses the `agentic-catalog-publish` namespace.

```sh
PYTHONPATH=src python3 -m agentic_portfolio.operator_release \
  --config "$RUN/runtime.json" --report "$RUN/run.json" \
  --reviewer "$REVIEWER" --ssh-private-key "$KEY" --allowed-signers "$SIGNERS" \
  --evidence "$RUN/qualification.json" --workbench "$RUN/workbench.html" \
  --confirm-local-publish
```

The [exporter](src/agentic_portfolio/export_qualification.py) checks the journal, candidate, signature, publication evidence and durable effect. A successful export qualifies only the local scenario. If the command fails, inspect the report and effect ledger before taking further action. An export failure can occur after publication.
