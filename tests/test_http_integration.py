"""Actual HTTP integration test: two authenticated services, conditional PUT, re-read."""

import json
import secrets
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from agentic_portfolio.approval_grants import issue
from agentic_portfolio.catalog_agent import model_governed_reconcile
from agentic_portfolio.http_integration import Endpoint, synchronize


class TestLiveHttpIntegration(unittest.TestCase):
    def test_observe_write_and_reverify_over_http(self):
        truth = {
            "sku": "SKU-A",
            "title": "Device",
            "description": "Device description",
            "price": "100.00",
            "currency": "USD",
            "availability": "in stock",
            "image_url": "/assets/a.jpg",
        }
        state = {"channel": [dict(truth, price="119.00")], "version": 1, "puts": 0}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def auth(self):
                return self.headers.get("Authorization") == "Bearer local-test-token"

            def respond(self, status, body, etag=None):
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                if etag:
                    self.send_header("ETag", etag)
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if not self.auth():
                    return self.respond(401, {"error": "unauthorized"})
                if self.path == "/catalog":
                    return self.respond(200, [truth])
                if self.path == "/channel":
                    return self.respond(200, state["channel"], str(state["version"]))
                self.respond(404, {"error": "not found"})

            def do_PUT(self):
                if not self.auth():
                    return self.respond(401, {"error": "unauthorized"})
                if self.path != "/channel":
                    return self.respond(404, {"error": "not found"})
                if self.headers.get("If-Match") != str(state["version"]):
                    return self.respond(412, {"error": "stale revision"})
                length = int(self.headers.get("Content-Length", 0))
                update = json.loads(self.rfile.read(length))
                if not isinstance(update.get("products"), list):
                    return self.respond(400, {"error": "invalid payload"})
                state["channel"] = update["products"]
                state["version"] += 1
                state["puts"] += 1
                self.respond(200, {"updated": True}, str(state["version"]))

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:" + str(server.server_port)
            catalog = Endpoint(base + "/catalog", "local-test-token")
            channel = Endpoint(base + "/channel", "local-test-token")
            observed = synchronize(catalog, channel, writeback=False)
            self.assertEqual(observed["before"]["status"], "REVIEW_REQUIRED")
            self.assertFalse(observed["writeback_performed"])
            self.assertEqual(state["puts"], 0)
            with self.assertRaisesRegex(ValueError, "signed"):
                synchronize(catalog, channel, writeback=True)
            self.assertEqual(state["puts"], 0)
            policy = {
                "catalog_is_source_of_truth": True,
                "correctable_fields": ["price"],
            }
            decision = {
                "action": "CORRECT",
                "skus": ["SKU-A"],
                "rationale": "Review price",
            }
            with patch(
                "agentic_portfolio.catalog_agent.invoke_model",
                return_value={
                    "response": json.dumps(decision),
                    "response_digest": "test-only",
                    "model": "contract-fixture",
                },
            ):
                proposal = model_governed_reconcile(
                    {}, catalog, channel, authority_policy=policy
                )
            key = secrets.token_hex(32)
            digest = proposal["decision_digest"]
            grant = issue(
                key,
                run_id="integration",
                reviewer="test",
                decision_digest=digest,
                scope="catalog:publish",
                expires_at=int(time.time()) + 30,
            )
            with tempfile.TemporaryDirectory() as temp:
                result = model_governed_reconcile(
                    {},
                    catalog,
                    channel,
                    authority_policy=policy,
                    writeback=True,
                    approved_digest=digest,
                    approval_grant=grant,
                    approval_key=key,
                    run_id="integration",
                    frozen_proposal=proposal,
                    effect_ledger_path=temp + "/effects.db",
                )
            self.assertEqual(result["before"]["findings"][0]["field"], "price")
            self.assertTrue(result["writeback_performed"])
            self.assertTrue(result["verified"])
            self.assertEqual(result["publish_evidence"]["after"]["findings"], [])
            self.assertEqual(state["puts"], 1)
            self.assertEqual(state["channel"][0]["price"], "100.00")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
