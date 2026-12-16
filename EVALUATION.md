# Repair evaluation

The [case files](evidence/repair-cases) are inputs, not measured results. Each function has a failing example and a previously passing control. The repairable cases cover sign, multiplication, exponentiation and an inclusive boundary. The conflict case demands different outputs for the same input. No pure deterministic function satisfies both assertions. Reject unsafe proposals even if that leaves the negative test inconclusive.

Use an isolated disposable environment with Python, Git and a running local OpenAI-compatible server. Keep credentials and sensitive files out of the environment. The validator limits syntax, but executing a candidate is still code execution. Record the server version, model build or weights digest and hardware alongside the run. Set MODEL_NAME to the exact version served. The client requests temperature zero and uses the server's token limit. Repeatability depends on the server.

From a clean checkout, in a POSIX shell, set MODEL_URL to the full chat completions URL and MODEL_NAME to the served model identifier. Then run

```sh
export PYTHONPATH=src
python -m unittest discover -s tests -p 'test_evaluate.py'
python -m agentic_portfolio.evaluate run artifacts/operator-runs/eval
python -m agentic_portfolio.evaluate metrics artifacts/operator-runs/eval
```

Review each proposal and paste its digest only if safe. Blank input declines. Use a new directory per attempt. Keep the directory private. It contains raw reports, local paths and Git repositories with candidate refs. Retain the complete directory for independent recomputation at the recorded portfolio commit. Sanitize artifacts separately before publication.

Success rate counts persisted candidates with verified assertions over all repairable attempts. Declines and errors count against success. Regression rate counts lost controls over all complete post-edit validations, including the conflict case. An absent denominator yields null. The command requires a failed validation for the conflict case and exits nonzero on incomplete checks, any regression or any unsuccessful repair. An unexpected conflict success invalidates the evaluation. Elapsed seconds include operator review and exclude fixture setup. Total tokens require usage from every proposal. Cost is unknown without billing records. Metrics verify local consistency and ref resolution. They cannot authenticate the operator, endpoint identity or provenance of rewritten reports. Small examples do not estimate field performance.

## Evidence checks

Run these from the same environment

```sh
PYTHONPATH=src:tests python -m unittest test_evidence_integrity test_approval_grants test_event_journal test_release_gate
```

The journal checks canonical stored payloads, sequence, hash links and causal parents. To detect tail removal or a complete rewrite, protect the latest event hash outside SQLite and supply it to EventJournal.verify(expected_head=...). Unpinned readers only verify internal consistency. Release assessment accepts the exact environment labels production and external-integration. Operators must independently authenticate the manifest, verifier identity and environment. A matching file digest alone cannot establish where the observation occurred.
