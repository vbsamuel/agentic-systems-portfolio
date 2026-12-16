# Trust boundaries

The operator supplies a trusted repository, allowlist and test command. Verify the destination before sending source snippets or failure output. A [deployment policy](docs/MODEL_ROUTING.md) selected by `MODEL_ROUTER` takes precedence over local defaults and explicit endpoints. Use only approved data. Treat responses, diagnostic text and rendered diffs as untrusted.

| Threat | Control | Remaining risk |
| --- | --- | --- |
| Instructions embedded in source | Restrict proposal shape, path and replacement. Review the exact edit before approval. | A syntactically valid change can still be harmful. Reject changes that disable checks or special-case tests. |
| Credentials in the execution environment | Use an isolated account and inject only necessary credentials. | The validator inherits many environment variables. Removing `PYTHONPATH` does not remove API tokens. The local admission client is also trusted code. |
| Unexpected edits | Detached worktree, bounded replacement and diff review | A linked worktree shares Git metadata. Tests, hooks and model-authored code can execute with operator privileges. Use an isolated machine without secrets. |
| Stale or misleading test result | Require a failing baseline, rerun with a fresh bytecode cache and enforce a timeout | Flaky tests and unrelated failures can mislead. A timeout may leave descendants. Inspect the failure reason. |
| Misapplied approval | Compare the displayed digest. Separately verify signed grants where required. | Interactive confirmation alone provides no proof of reviewer identity. Protect signing keys and trusted time. |
| Evidence changes | Verify journal hashes and inspect raw events before relying on derived views | A local writer can replace an entire chain or truncate it. Anchor the expected head independently. |
| Overstated release status | Keep demo evidence separate from production qualification | Environment labels require independent provenance. A ref never authorizes deployment. |

Stop on missing evidence, invalid input, rejection, failed validation or inconsistent scope. Preserve local diagnostics privately. Review before sharing because logs may include file contents, paths and model output. A human decides whether to merge. An authorized release owner separately decides whether to deploy.
