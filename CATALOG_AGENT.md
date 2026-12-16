# Catalog decisions

The local example compares authoritative products with a published collection. The [comparison](src/agentic_portfolio/catalog.py) indexes records by SKU and checks title, description, price, currency, availability and image URL. Missing or duplicate identifiers raise an error. A missing product on either side requires escalation.

For example, the [synthetic input](config/local-vertical.example.json) lists P-1 at 119.00 USD on the channel and 100.00 USD in the authoritative collection. Verify that the proposed correction covers P-1, that price is authorized and that replacing the collection will preserve unrelated data. If any of those checks fail, stop before signing.

## What the model can decide

The [decision validator](src/agentic_portfolio/catalog_agent.py) accepts `action`, `skus` and `rationale`. The SKU set must match the findings. `ESCALATE` stops publication. `CORRECT` requires explicit source authority and permission for every affected field. The decision digest covers the decision, authority policy, both collection hashes and the published version tag.

**Inspect the whole collection before signing.** The allowed fields constrain the findings that qualify for correction. The HTTP request replaces the published collection with authoritative products. Fields outside the comparison can also change. Readback checks the compared fields and cannot establish equality of arbitrary metadata.

## How to investigate a write

The [operator procedure](OPERATOR_RELEASE.md) binds a signed grant to the saved decision. The publisher rereads the inputs, records the intended and previous products, then sends a version-conditional `PUT`. A separate `GET` supplies the verification data.

| Observation | QA action |
| --- | --- |
| `SOURCE_DRIFT` or `APPROVAL_MISMATCH` | Recompare the inputs and obtain a fresh decision. |
| `FAILED_VERIFICATION` | Examine the remaining findings. The service may already have changed. |
| `EFFECT_UNCERTAIN` | Preserve the ledger. A lost response can follow a committed write even when the report says `writeback_performed` is false. |
| `VERIFIED_RECOVERED` | Check the recovered effect ID and readback against the original intent. Recovery observed the desired state without issuing another write. |

The [effect ledger](src/agentic_portfolio/effect_ledger.py) classifies a match to the previous state as `RETRY_REQUIRES_REVIEW` when the desired state is absent. An unexpected state remains `UNCERTAIN`. Neither result authorizes a retry. See the [interrupted publication tests](tests/test_effect_recovery_vertical.py).
