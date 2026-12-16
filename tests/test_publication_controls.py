"""Exercise transport failures, decision grounding and publication recovery."""

import hashlib
import json
import runpy
import secrets
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agentic_portfolio import catalog_agent as agent
from agentic_portfolio import http_integration as http
from agentic_portfolio import product_service as service
from agentic_portfolio.approval_grants import issue
from agentic_portfolio.effect_ledger import EffectLedger


def observation(price):
    row = dict.fromkeys(service.FIELDS, "test")
    row.update(sku="item", price=price)
    return {
        "sha256": hashlib.sha256(json.dumps(row).encode()).hexdigest(),
        "etag": "1",
        "body": [row],
        "status": 200,
    }


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = observation("10")
        self.channel = observation("11")
        self.policy = {
            "catalog_is_source_of_truth": True,
            "correctable_fields": ["price"],
        }
        self.decision = {
            "action": "CORRECT",
            "skus": ["item"],
            "rationale": "Price discrepancy",
        }
        self.proposal = agent.decide(
            {}, self.source, self.channel, self.policy, {"decision": self.decision}
        )
        self.digest = self.proposal["decision_digest"]
        self.key = secrets.token_hex(32)
        self.grant = issue(
            self.key,
            run_id="review",
            decision_digest=self.digest,
            reviewer="test",
            expires_at=int(time.time()) + 120,
            scope="catalog:publish",
        )
        self.options = dict(
            authority_policy=self.policy,
            frozen_proposal=self.proposal,
            approval_grant=self.grant,
            run_id="review",
            approved_digest=self.digest,
            approval_key=self.key,
            writeback=True,
            effect_ledger_path=str(self.root / "effects.db"),
        )

    def reconcile(self, reads, **options):
        with patch.object(agent, "call", side_effect=reads) as transport:
            result = agent.model_governed_reconcile(
                {}, None, None, **(self.options | options)
            )
            if (
                not result["writeback_performed"]
                and result["status"] != "EFFECT_UNCERTAIN"
            ):
                self.assertFalse(
                    any(
                        c.kwargs.get("method") == "PUT"
                        for c in transport.call_args_list
                    )
                )
            return result["status"]

    def test_bad_decisions(self):
        for proposal in (
            {},
            {"decision": {}},
            {"decision": self.decision | {"action": "DELETE"}},
            {"decision": self.decision | {"rationale": " "}},
        ):
            with self.subTest(proposal=proposal), self.assertRaises(ValueError):
                agent.decide({}, self.source, self.channel, self.policy, proposal)
        with self.assertRaisesRegex(ValueError, "identity"):
            agent.decide(
                {},
                self.source,
                self.channel | {"body": []},
                self.policy | {"correctable_fields": ["page"]},
                self.proposal,
            )
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            self.reconcile([self.source, observation("15")])

    def test_authorization_and_drift(self):
        pair = [self.source, self.channel]
        for options in (
            {"approval_grant": {"auth_type": "openssh"}},
            {
                "approval_grant": {"auth_type": "openssh"},
                "approval_allowed_signers": "unused",
            },
            {"approval_key": None},
            {"approval_grant": self.grant | {"reviewer": "other"}},
        ):
            self.assertEqual(
                self.reconcile(pair, **options), "AUTHENTICATED_APPROVAL_REJECTED"
            )
        self.assertEqual(
            self.reconcile(pair * 2, effect_ledger_path=None), "EFFECT_LEDGER_REQUIRED"
        )
        self.assertEqual(
            self.reconcile(pair + [self.source, observation("12")]), "SOURCE_DRIFT"
        )

    def test_recovery_never_retries_an_uncertain_write(self):
        pair = [self.source, self.channel]
        self.assertEqual(
            self.reconcile(pair * 2 + [TimeoutError()]), "EFFECT_UNCERTAIN"
        )
        self.assertEqual(
            self.reconcile([], approval_grant=None), "AUTHENTICATED_APPROVAL_REQUIRED"
        )
        self.assertEqual(self.reconcile([self.channel, self.source]), "SOURCE_DRIFT")
        self.assertEqual(self.reconcile(pair), "RETRY_REQUIRES_REVIEW")

    def test_readback_contradicts_write(self):
        pair = [self.source, self.channel]
        self.assertEqual(
            self.reconcile(pair * 2 + [{"status": 200}, self.channel]),
            "FAILED_VERIFICATION",
        )

    def test_intent_identity_mismatch(self):
        ledger = EffectLedger(self.options["effect_ledger_path"])
        identity = hashlib.sha256(("review|" + self.digest).encode()).hexdigest()
        ledger.prepare(
            identity,
            "wrong",
            self.digest,
            {"desired_products": [], "previous_products": []},
        )
        with self.assertRaisesRegex(ValueError, "identity"):
            self.reconcile([])

    def test_endpoint_validation(self):
        for url, token in [
            ("/bad", "x"),
            ("http://example.org", "x"),
            ("https://example.org/#fragment", "x"),
            ("https://example.org", ""),
        ]:
            with self.assertRaises(ValueError):
                http.Endpoint(url, token)
        with self.assertRaisesRegex(ValueError, "redirect"):
            http.RejectRedirect().redirect_request(None, None, 302, None, None, None)
        with patch.object(http, "build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = (
                b"x" * (16 * 1024 * 1024 + 1)
            )
            with self.assertRaisesRegex(ValueError, "size"):
                http.call(http.Endpoint("http://localhost", "test"))
        with (
            patch.object(http, "call", return_value={"body": {}}),
            self.assertRaisesRegex(ValueError, "arrays"),
        ):
            http.synchronize(None, None)

    def test_service_rejects_inconsistent_requests(self):
        db = self.root / "db"
        with self.assertRaises(ValueError):
            service.create_db(db, self.source["body"], [{}])
        service.create_db(db, self.source["body"], self.channel["body"])
        server = service.serve(db, self.key, "127.0.0.1", 0)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}/"
        products = {"products": self.source["body"]}
        for method, path, key, payload, status in [
            ("GET", "published", "bad", None, 401),
            ("GET", "missing", self.key, None, 404),
            ("PUT", "published", "bad", products, 401),
            ("PUT", "catalog", self.key, products, 403),
            ("PUT", "published", self.key, None, 413),
            ("PUT", "published", self.key, {"products": []}, 400),
            ("PUT", "published", self.key, {"products": [{"sku": "x"}]}, 400),
            (
                "PUT",
                "published",
                self.key,
                {"products": [self.source["body"][0] | {"sku": "foreign"}]},
                409,
            ),
        ]:
            with (
                self.subTest(status=status),
                self.assertRaisesRegex(RuntimeError, str(status)),
            ):
                http.call(http.Endpoint(base + path, key), method, payload, "1")
        endpoint = http.Endpoint(base + "published", self.key)
        with self.assertRaisesRegex(RuntimeError, "412"):
            http.call(endpoint, "PUT", products, "old")
        self.assertEqual(http.call(endpoint)["body"], self.channel["body"])

    def test_service_cli_releases_listener(self):
        cfg = self.root / "config.json"
        cfg.write_text(
            json.dumps(
                {
                    "service": {
                        "database": str(self.root / "db"),
                        "token": self.key,
                        "host": "127.0.0.1",
                        "port": 0,
                    }
                }
            )
        )
        with (
            patch.object(sys, "argv", ["service", "--config", str(cfg)]),
            patch(
                "http.server.ThreadingHTTPServer.serve_forever",
                side_effect=KeyboardInterrupt,
            ),
            patch(
                "http.server.ThreadingHTTPServer.server_close",
                autospec=True,
                side_effect=service.ThreadingHTTPServer.server_close,
            ) as close,
            self.assertRaises(KeyboardInterrupt),
        ):
            runpy.run_module("agentic_portfolio.product_service", run_name="__main__")
        close.assert_called_once()

    def test_review_cli_preserves_failure_and_proposal(self):
        cfg = self.root / "config.json"
        out = self.root / "result.json"
        endpoint = {"url": "http://localhost", "token": self.key}
        cfg.write_text(
            json.dumps(
                {
                    "catalog": {"authoritative": endpoint, "published": endpoint},
                    "model_endpoint": {},
                }
            )
        )
        response = {
            "response": "```json\n"
            + json.dumps(self.decision | {"action": "ESCALATE"})
            + "\n```",
            "response_digest": "test-only",
            "model": "contract-test",
        }
        for reads, status in [
            ([TimeoutError()], "FAILED"),
            ([self.source, self.channel], "ESCALATED"),
        ]:
            with (
                patch.object(
                    sys, "argv", ["cli", "--config", str(cfg), "--output", str(out)]
                ),
                patch.object(agent, "call", side_effect=reads),
                patch.object(agent, "invoke_model", return_value=response),
                self.assertRaises(SystemExit) as error,
            ):
                runpy.run_module("agentic_portfolio.catalog_cli", run_name="__main__")
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(json.loads(out.read_text())["status"], status)
