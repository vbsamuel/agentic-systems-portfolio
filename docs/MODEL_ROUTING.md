# Model deployment and learning from repair outcomes

The demo defaults to Gemma 4 12B through a local OpenAI-compatible reference endpoint. The [quickstart](../QUICKSTART.md) also covers selecting one OpenAI-compatible server. Use a policy to restrict the set of deployments, select by task or compare observed outcomes. A model can propose a change. It cannot choose its destination, expand its permissions or approve its own proposal.

## Inspect a route without sending a prompt

Run these commands from the repository root in Bash. The example permits only the local Gemma deployment. The DeepSeek entry is dormant. The first command that sends a prompt is the demo.

```sh
export PYTHONPATH=src
export MODEL_ROUTER="$PWD/config/model-router.example.json"
export MODEL_ROUTER_SHA256="$(sha256sum "$MODEL_ROUTER" | cut -d' ' -f1)"
for task in repair diagnosis catalog
do
  python3 -m agentic_portfolio.model_router "$task" "$MODEL_ROUTER" \
    --sha256 "$MODEL_ROUTER_SHA256" || exit 1
done
```

Each decision includes the policy file digest, the required capabilities, eligible deployment fingerprints, scores and selected name. Compare the selected name with the URL, model, revision and protocol in the [policy](../config/model-router.example.json). A successful preview establishes eligibility only. It does not probe connectivity, check credentials or attest to installed weights.

```sh
python3 -m agentic_portfolio.demo
```

For managed use, supply the digest independently from a trusted deployment process. Computing a digest from the same file detects subsequent changes only. Protect the policy, environment and executable from modification. Restrict network egress separately. An operator who controls the process can unset the routing variables or use the transport directly.

## Local admission

The OpenAI-compatible route for `http://127.0.0.1:1234/v1/chat/completions` uses the trusted host executable `/usr/local/bin/local-model-chat chat` when installed. That path must be administrator-controlled. The executable is a client of a persistent reference runtime. It accepts a single JSON document on stdin containing model, task, messages, temperature and optional max_tokens. It must emit one bounded OpenAI-compatible response with a matching model ID on stdout, or exit nonzero. The application passes no bearer header in the document. Credentials for local inference belong to the host client. A failed client call ends the attempt.

On a host without that client the adapter sends a request directly to the selected service. Such deployments must enforce their own memory, context, concurrency and cancellation limits. Bind the service to loopback, disable uncoordinated automatic loading and check resident identity before accepting work. A reference response does not qualify a native inference engine.

## Bring a deployment

Copy the policy outside the checkout. Assign a unique deployment name under `deployments`. Set `provider`, `model`, `revision`, `protocol`, `url` and `capabilities`. Use an immutable model identifier or artifact digest for the revision when available. The provider and revision are operator declarations. Verify artifact provenance and the serving endpoint separately. Managed calls require the response model ID to match the configured ID exactly. Use the canonical ID if your server expands aliases. This check happens after transmission and relies on the server telling the truth. A mutable tag can change behind a stable URL.

* For [Ollama chat](https://docs.ollama.com/api/chat), use `ollama` with the full `/api/chat` URL. The adapter disables streaming and maps the generation limit to `options.num_predict`.
* For OpenAI-compatible chat completions, use `openai` with the full chat completions URL and exact server model ID. Set the optional `token_env` to the **name** of a credential variable. A missing required credential stops dispatch.
* To prefer DeepSeek for code while keeping Gemma for product comparisons, verify the local server ID and set `allowed` to `["deepseek-local", "gemma-local"]`. To exclude it entirely, keep the original list. Never add an unapproved deployment for availability.

| Task | Required capabilities | Information transmitted |
| --- | --- | --- |
| repair | chat, code, json | Selected source, validation command and observed failure |
| diagnosis | chat, code | Git revision and validation result |
| catalog | chat, catalog, json | Observed discrepancies and, for decisions, authority policy and record digests |

The [router](../src/agentic_portfolio/model_router.py) filters by the ordered allowlist and requires every task capability. Labels express operator qualifications. Test them against representative inputs before adding a deployment. The workflow retains its system prompt and optional output token limit. Managed routing replaces URL, model, protocol and credentials. The [adapter](../src/agentic_portfolio/model_adapter.py) permits HTTPS and loopback HTTP, bypasses environment proxies and refuses redirects. A failed request ends the attempt. No second provider receives the prompt.

Managed requests have a 180-second socket timeout and a 100,000-byte response ceiling. A socket timeout does not bound the entire workflow. Missing usage or price stays unknown. Ollama totals require both prompt and completion counts. Trace events record the decision and call outcome. The repair request event also binds the route into the proposal's approval lineage. Model generation can vary even at temperature zero. Replay reconstructs the recorded decision without regenerating text.

## Derive and evaluate a candidate policy

This is an offline contextual bandit. The task supplies the context and each eligible deployment is an action. Training distills externally verified outcomes into a routing preference. It does not fine-tune weights, retain prompt text in the policy or provide factual memory. There is no automatic exploration on user traffic.

For a managed repair, retain the original report and its independently recorded SHA-256. Check successful candidates against their Git objects using the [repair verification procedure](../REPAIR_AGENT.md). The extractor checks the file digest and replays the event chain. It counts a persisted verified candidate as one and a failed independent verification as zero. Declines, outages and incomplete reports cannot supply either label. A report hash alone cannot establish whether a validator was trustworthy.

```sh
python3 -m agentic_portfolio.model_router experience "$TRAIN_REPORT" \
  --sha256 "$TRAIN_SHA256"
python3 -m agentic_portfolio.model_router update "$MODEL_ROUTER" \
  --sha256 "$MODEL_ROUTER_SHA256" \
  --training "$TRAIN_REPORT" "$TRAIN_SHA256" \
  --validation "$HOLDOUT_REPORT" "$HOLDOUT_SHA256" > "$NEW_POLICY"
```

Use a **new, private output path**. Enable Bash noclobber with `set -C` before redirecting output. The shell truncates its target before starting Python. Repeat either flag for additional reports. The update retains previous observations and emits a candidate to stdout only after validation. Each row contains a task, deployment fingerprint, report integrity digest, verification flag and binary outcome. Never ingest records supplied by the model. The policy file is trusted input. Hand-written rows can falsely assert verification. Automated extraction covers repair only.

For each task and deployment, the [estimator](../src/agentic_portfolio/learning.py) starts with a Beta(1,1) prior. After s successes in n training trials, its posterior mean is (s + 1) / (n + 2). With no observations for the task, all scores are one half. The first allowed eligible deployment wins ties. Otherwise every eligible deployment needs training and disjoint validation observations. Each must beat the constant one-half predictor's Brier loss of 0.25. Loss is the mean squared difference between the frozen probability and binary outcomes. The highest passing posterior mean wins. Missing support, duplicate evidence or a failing deployment blocks the learned route.

A low Brier loss can describe a model that reliably fails. Require acceptable task success, regression rate, latency and resource use before adoption. Compare on matched workloads across deployments. Keep related defects in the same partition and include older behavioral contracts alongside new cases. Refresh holdouts between evaluations to reduce selection bias. Different report hashes do not guarantee independent cases. Only attempted and validated actions receive labels, so the score cannot estimate how an untried model would have performed.

Preview the candidate with the first command block using its new path and digest. Promote by switching the protected path and pin together. Keep prior versions for rollback. Changing deployment metadata changes its fingerprint and requires fresh evidence. The router recomputes scores from the full history on each call. File size and processing time grow with retained observations.

## Reproduce the controls

```sh
for suite in model_adapter model_router learning replay
do
  python3 -m unittest discover -s tests -p "test_${suite}.py" -v || exit 1
done
```

The transport tests use a loopback HTTP fixture. The replay tests exercise Git and validators with controlled proposals. These checks measure protocol and decision behavior. Assess model quality separately with the [evaluation workflow](../EVALUATION.md).
