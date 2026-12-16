# What the release gate can decide

[The gate](src/agentic_portfolio/release_gate.py) checks a supplied evidence package. It returns a decision and writes a report. It cannot deploy, merge, sign an approval or establish the identity of an observer. A verified local repair covers one candidate in one repository. Release review also requires independent observations of the target systems.

## Reproduce a blocked decision

Run this in Bash at the repository root. The empty manifest contains no assertions. A missing command or unreadable file must never count as a successful rejection.

```bash
(
set -eu
export PYTHONPATH=src
scratch=$(mktemp -d)
printf '%s\n' '{"evidence":[]}' > "$scratch/manifest.json"
rc=0
python3 -m agentic_portfolio.release_gate \
  --manifest "$scratch/manifest.json" --evidence-root "$scratch" \
  --output "$scratch/decision.json" || rc=$?
test "$rc" -eq 2
python3 - "$scratch/decision.json" <<'PY'
import json, sys
from pathlib import Path
from agentic_portfolio.release_gate import CAPABILITIES, SYSTEMS

if not __debug__:
    raise RuntimeError("Run without Python optimization to enable the checks")
decision = json.loads(Path(sys.argv[1]).read_bytes())
required = {(s, c) for s in SYSTEMS for c in CAPABILITIES}
rows = decision["gates"]
assert decision["release"] == "BLOCKED" and decision["passed"] == 0
assert decision["required"] == len(required) == len(rows)
assert {(r["system"], r["capability"]) for r in rows} == required
assert all(r["errors"] == ["MISSING_EVIDENCE"] for r in rows)
PY
)
```

For an actual assessment, supply an independently collected manifest, a read-only evidence root and a new output path outside that root. Treat malformed input, missing output and any unexpected exit as inconclusive. Never reuse a previous decision after a failed command.

## Evidence contract

Each element of the JSON array `evidence` describes one system and capability pair. Supply one record per pair for both `engineering` and `catalog`. The table describes what a reviewer should inspect in the artifacts. The code checks metadata and bytes.

| Capability | Independent observation to request |
| --- | --- |
| `source_integration` | Authorized source snapshot, revision and observed discrepancy |
| `autonomous_investigation` | Tool observations supporting the diagnosis, including contradictory findings |
| `model_decisions` | Request identity, actual model version, response digest and policy decision |
| `real_mutations` | Target-side record of the exact change and its effect identifier |
| `independent_verification` | Separate before and after readback against the stated acceptance criterion |
| `durable_recovery` | Interrupted operation followed by reconciliation without duplicate effects |
| `stage_telemetry` | Ordered, correlated events for attempts, failures and completion |
| `human_approval` | Identity, scope, expiry, digest binding and a demonstrated rejection |
| `production_qualification` | Target workload, measured limits, incident recovery and authorization for that environment |

Use `check_id` equal to `system:capability`, the matching `system` and `capability`, and `status` equal to `PASS`. Include `source_revision`, `run_id`, `independent_verifier`, `environment` and a nonempty `measured_result` object. Only the exact environment labels `production` and `external-integration` qualify. Set `evidence_file` to a relative path resolving to a nonblank file within the root and `evidence_sha256` to the lowercase SHA-256 of its raw bytes.

## Reject false confidence

Run the fault checks with Python and Git in the same checkout.

```bash
PYTHONPATH=src:tests python3 -m unittest -v test_release_gate test_evidence_integrity \
  test_extra_evidence.EvidenceTests.test_release_cli_blocks_missing_or_escaping_artifacts
```

| Probe | Required observation |
| --- | --- |
| [Alter an artifact or omit a check](tests/test_release_gate.py) | Inspect `gates[].errors` for `ARTIFACT_DIGEST_MISMATCH` or `MISSING_EVIDENCE` |
| [Use mock environment labels or an empty artifact](tests/test_evidence_integrity.py) | `NOT_PRODUCTION_PATH` or `EMPTY_ARTIFACT` |
| [Remove the path or escape the evidence root](tests/test_extra_evidence.py) | `NO_ARTIFACT` or `INVALID_ARTIFACT_PATH` |
| [Repeat a system and capability pair](tests/test_release_gate.py) | `duplicate_checks` identifies the pair and `release` remains `BLOCKED` even if every individual gate passes |

Read the top-level `release` and exit code together. A complete, duplicate-free package returns `PASS` and exits zero. Distinct strings for verifier and run IDs cannot prove separation of duties. A nonempty measurement can be irrelevant, and different checks can reuse one file. The gate does not authenticate the manifest, enforce a common revision across records or inspect measurement semantics. Verify those properties against trusted external records before making any release decision.
