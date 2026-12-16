"""Integration qualification: real Git patch, real SQLite-backed HTTP server,
real conditional update and reread; controlled model and reviewer inputs.
"""

import json
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from env_scope import temporary_env

from agentic_portfolio.approval_grants import issue
from agentic_portfolio.vertical import run


class VerticalTests(unittest.TestCase):
    def test_actual_git_and_http_mutations_under_one_run(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            config = {
                "model_endpoint": {"url": "http://localhost"},
                "catalog_model_driven": True,
                "catalog_authority_policy": {
                    "catalog_is_source_of_truth": True,
                    "correctable_fields": ["price"],
                },
                "approvals": {
                    "engineering_worktree_mutation": True,
                    "catalog_writeback": False,
                },
                "vertical": {
                    "workspace": str(base / "workspace"),
                    "project_files": {
                        "app.py": "def add_two(x):\n    return x + 1\n",
                        "test_app.py": "import unittest\nfrom app import add_two\nclass Verify(unittest.TestCase):\n    def test_contract(self):\n        self.assertEqual(add_two(3),5)\n",
                    },
                    "allowed_files": ["app.py"],
                    "validation_command": ["python", "-m", "unittest", "discover"],
                    "timeout_seconds": 30,
                    "http_timeout_seconds": 5,
                    "commit_identity": {
                        "name": "Verifier",
                        "email": "verifier@example.invalid",
                    },
                    "authoritative_products": [
                        {
                            "sku": "A",
                            "title": "A",
                            "description": "A",
                            "price": "1.00",
                            "currency": "USD",
                            "availability": "in stock",
                            "image_url": "a",
                        }
                    ],
                    "published_products": [
                        {
                            "sku": "A",
                            "title": "A",
                            "description": "A",
                            "price": "2.00",
                            "currency": "USD",
                            "availability": "in stock",
                            "image_url": "a",
                        }
                    ],
                },
            }
            response = {
                "response": json.dumps(
                    {
                        "path": "app.py",
                        "old_text": "return x + 1",
                        "new_text": "return x + 2",
                        "rationale": "contract",
                    }
                ),
                "model": "test-adapter",
                "usage": {},
                "response_digest": "test",
            }
            artifact = base / "out.json"
            decision = {
                **response,
                "response": json.dumps(
                    {"action": "CORRECT", "skus": ["A"], "rationale": "Price drift"}
                ),
            }
            with (
                patch(
                    "agentic_portfolio.repair_agent.invoke_model", return_value=response
                ),
                patch(
                    "agentic_portfolio.live_e2e.review",
                    side_effect=lambda report: report["proposal_digest"],
                ),
                patch(
                    "agentic_portfolio.catalog_agent.invoke_model",
                    return_value=decision,
                ),
            ):
                pending = run(config, str(artifact))
            self.assertEqual(pending["state"], "BLOCKED_CATALOG")
            self.assertFalse(pending["catalog"]["writeback_performed"])
            digest = pending["catalog"]["decision_digest"]
            key = secrets.token_hex(32)
            config.update(
                resume_verified_engineering=True,
                catalog_approved_digest=digest,
                catalog_approval_grant=issue(
                    key,
                    run_id=pending["run_id"],
                    decision_digest=digest,
                    reviewer="fixture",
                    expires_at=int(time.time()) + 120,
                    scope="catalog:publish",
                ),
            )
            config["approvals"]["catalog_writeback"] = True
            with patch("agentic_portfolio.live_e2e.execute_repair") as repeat:
                with (
                    patch.dict(config["vertical"], timeout_seconds=31),
                    self.assertRaisesRegex(ValueError, "policy changed"),
                ):
                    run(config, str(artifact))
                repeat.assert_not_called()
            with temporary_env({"AGENTIC_APPROVAL_SIGNING_KEY": key}):
                result = run(config, str(artifact))
            self.assertEqual(result["run_id"], pending["run_id"])
            self.assertEqual(result["state"], "PASS", result)
            self.assertEqual(
                result["engineering"]["status"], "VERIFIED_CANDIDATE_PERSISTED"
            )
            self.assertTrue(result["catalog"]["verified"])
            self.assertTrue(result["catalog"]["writeback_performed"])
            self.assertEqual(
                result["catalog"]["publish_evidence"]["after"]["findings"], []
            )
            self.assertEqual(len(result["stages"]), 4)
            self.assertTrue(artifact.is_file())
            self.assertTrue((base / "workspace" / "catalog.db").is_file())


if __name__ == "__main__":
    unittest.main()
