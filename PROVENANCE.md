# Software and evidence provenance

The Python implementation and accompanying documentation are proprietary. The [license](LICENSE) governs use and redistribution. Commercial use requires a separate paid agreement with the [repository owner](https://github.com/vbsamuel).

The [package metadata](pyproject.toml) describes the Python package. Git, OpenSSH, model servers, model weights and development tools are supplied separately. Their respective terms apply.

## How to attribute a result

Start with the source revision and matching [workflow run](https://github.com/vbsamuel/agentic-systems-portfolio/actions/workflows/verify.yml). For a pull request, use the revision in the test plan to identify the checkout that actually ran.

| Evidence | What to check |
| --- | --- |
| [Test plan and outcomes](tools/verify_suite.py) | Match the plan hash, input hashes and test IDs. Check for errors and omissions. |
| [Workflow receipts](tools/verify_workflows.py) | Match the plan and outcomes digests to the same checkout. A focused receipt identifies the controls executed for one workflow. It contains no proof of a live deployment. |
| [Repair report](src/agentic_portfolio/repair_agent.py) | Compare the file digest with the value retained separately at execution. Verify the event sequence and terminal state through [replay](SERVICE_MODEL.md). |
| [Git objects](tools/verify_candidate.py) | Compare the parent, path, file mode, blob bytes, diff and current ref in the original target repository. |
| [Evaluation inputs](evidence/repair-cases/) | Identify the synthetic defects and control cases. Use the [evaluation procedure](EVALUATION.md) to collect outcomes. Inputs alone supply no success rate. |

Tests that control model output exercise the surrounding software. Attribute a repair to a model only when the run used that model and its build, parameters, test inputs and observed results can be identified. Keep private reports out of public examples.
