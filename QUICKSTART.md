# Review a proposed repair

Use an authorized Linux checkout, Git and Python 3.10 or later. See [LICENSE](LICENSE). Work in an isolated environment with no private files or credentials. The demo uses the Python standard library.

Start a local OpenAI-compatible chat server with a model loaded. Substitute its actual model ID and full endpoint below. No paid provider is required.

```sh
git --version
python3 --version
git rev-parse HEAD
git status --short
export MODEL_URL=http://127.0.0.1:1234/v1/chat/completions
export MODEL_NAME='replace-with-loaded-model-id'
PYTHONPATH=src python3 -m agentic_portfolio.demo
```

Inspect the reported baseline, path, replacement and rationale. Decline unexpected changes. To authorize the displayed proposal, enter its digest when prompted. Inspect the reported repository and candidate ref with `git -C "$REPO" show "$REF"`, setting those variables from this run. Do not merge automatically.

## Troubleshooting

- **No model response** â€” Check the server, model ID, endpoint and any required local token. A health check alone cannot verify repair.
- **Invalid proposal or failing tests** â€” Keep the failure output. Inspect the actual diff and check coverage before trying again. Never relax the tests to qualify a candidate.
- **Dirty source** â€” Use a clean clone. Preserve uncommitted changes.
- **Can I check the controls offline?** Run `PYTHONPATH=src python3 -m unittest discover -s tests -v`. Some tests use controlled inputs. They cannot establish model behavior.
- **What does this add to a patch review?** A diff shows changed lines. The runner also constrains where the edit occurs and records the outcome of executing the selected check. Reviewers still judge intent, test adequacy and release risk.

See [repair details](REPAIR_AGENT.md) and [boundaries](BOUNDARIES.md).

## Reproduce quality checks

Use the Python and tool versions in the [workflow](.github/workflows/verify.yml). Run from the repository root.

```sh
ruff check src tests tools
ruff format --check src tests tools
mypy src tools
python tools/check_docs.py
python tools/check_services.py
export PYTHONPATH=src
coverage run --source=agentic_portfolio -m tools.verify_suite
python -m tools.check_mutations
coverage report -m
```

See the [coding standard](CODING_STANDARD.md) for test inventory changes and evidence review. The [coverage target](pyproject.toml) is a minimum, not a measured result. Inspect the coverage artifact for the exact commit under review.
