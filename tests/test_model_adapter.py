"""Exercise the real HTTP transport against a test-only loopback chat server."""

import hashlib
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import Mock, patch

from agentic_portfolio.integrated_run import invoke_model
from agentic_portfolio.model_adapter import chat

CONFIG = {
    "url": "http://127.0.0.1",
    "model": "fixture",
    "system_prompt": "Return JSON",
    "timeout_seconds": 3,
    "max_response_bytes": 512,
}


class ModelAdapterTests(unittest.TestCase):
    def test_chat_protocols_and_redirect_refusal(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return None

            def do_POST(self):
                request = json.loads(
                    self.rfile.read(int(self.headers["Content-Length"]))
                )
                requests.append((self.path, self.headers.get("Authorization"), request))
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/different")
                    self.end_headers()
                    return
                message = {"content": "test response"}
                if self.path == "/api/chat":
                    payload = {
                        "message": message,
                        "done": True,
                        "prompt_eval_count": 3,
                        "eval_count": 5,
                    }
                else:
                    payload = {
                        "choices": [{"message": message}],
                        "usage": {"total_tokens": 8},
                    }
                payload["model"] = request["model"]
                raw = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                config = dict(
                    CONFIG,
                    url=base + "/api/chat",
                    protocol="ollama",
                    max_tokens=10,
                    route="diagnosis",
                )
                with patch("agentic_portfolio.integrated_run.trace_emit") as trace:
                    answer = invoke_model(config, "diagnose")
                    self.assertEqual(
                        trace.call_args_list[0].args[1]["route"], "diagnosis"
                    )
                    self.assertEqual(trace.call_args.args[1]["usage"], answer["usage"])
                self.assertEqual(
                    answer["usage"],
                    {"prompt_tokens": 3, "completion_tokens": 5, "total_tokens": 8},
                )
                self.assertEqual(
                    answer["response_digest"],
                    hashlib.sha256(b"test response").hexdigest(),
                )
                config = dict(
                    CONFIG,
                    url=base + "/v1/chat/completions",
                    token="fixture",
                    max_tokens=10,
                )
                result = invoke_model(config, "diagnose")
                self.assertEqual(result["usage"], {"total_tokens": 8})
                with self.assertRaisesRegex(ValueError, "redirect"):
                    invoke_model(dict(config, url=base + "/redirect"), "diagnose")
            finally:
                server.shutdown()
                thread.join(timeout=3)
        self.assertEqual(len(requests), 3)
        messages = [
            {"role": "system", "content": "Return JSON"},
            {"role": "user", "content": "diagnose"},
        ]
        self.assertEqual(
            requests[0],
            (
                "/api/chat",
                None,
                {
                    "model": "fixture",
                    "messages": messages,
                    "stream": False,
                    "options": {"temperature": 0, "num_predict": 10},
                },
            ),
        )
        self.assertEqual(
            requests[1],
            (
                "/v1/chat/completions",
                "Bearer fixture",
                {
                    "model": "fixture",
                    "messages": messages,
                    "temperature": 0,
                    "max_tokens": 10,
                },
            ),
        )

    def test_headless_reference(self):
        config = dict(
            CONFIG,
            url="http://127.0.0.1:1234/v1/chat/completions",
            task="repair",
            token="ignored",
        )
        with (
            patch("agentic_portfolio.model_adapter.Path.is_file", return_value=True),
            patch("agentic_portfolio.model_adapter.subprocess.run") as call,
        ):
            call.return_value.returncode = 0
            call.return_value.stdout = json.dumps(
                {"model": "fixture", "choices": [{"message": {"content": "answer"}}]}
            ).encode()
            self.assertEqual(chat(config, "question"), ("answer", {}))
            sent = json.loads(call.call_args.kwargs["input"])
            self.assertEqual(sent["task"], "repair")
            self.assertNotIn("ignored", str(sent))
            call.return_value.returncode = 2
            with self.assertRaisesRegex(ValueError, "admission"):
                chat(config, "question")

    def test_managed_identity(self):
        config = dict(CONFIG, route={"selected": "approved"})
        for actual in ("other", None, "fixture"):
            payload = {
                "choices": [{"message": {"content": "response"}}],
                "model": actual,
            }
            opener = Mock(return_value=io.BytesIO(json.dumps(payload).encode()))
            if actual == "fixture":
                self.assertEqual(chat(config, "test", opener), ("response", {}))
            else:
                with self.assertRaisesRegex(ValueError, "identity"):
                    chat(config, "test", opener)

    def test_invalid_configuration_never_sends(self):
        opener = Mock()
        for options in (
            {"protocol": "unknown"},
            {"url": "http://example.invalid"},
            {"url": "https://user@example.invalid"},
            {"max_tokens": 0},
            {"max_response_bytes": -1},
            {"timeout_seconds": float("inf")},
            {"timeout_seconds": False},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                chat(dict(CONFIG, **options), "diagnose", opener)
        opener.assert_not_called()

    def test_incomplete_responses_and_usage(self):
        choice = {"message": {"content": "partial"}}
        for protocol, reply in (
            ("ollama", {"done": False, **choice}),
            ("ollama", {"done": True, "done_reason": "length", **choice}),
            ("ollama", {"done": True, "eval_count": False, **choice}),
            ("openai", {"error": {"message": "unavailable"}}),
            ("openai", {"choices": []}),
            ("openai", {"choices": [dict(choice, finish_reason="length")]}),
            ("openai", {"choices": [choice], "usage": {"total_tokens": -1}}),
            ("openai", {"choices": [{}]}),
        ):
            with (
                self.subTest(protocol=protocol, reply=reply),
                self.assertRaises(ValueError),
            ):
                chat(
                    dict(CONFIG, protocol=protocol),
                    "prompt",
                    Mock(return_value=io.BytesIO(json.dumps(reply).encode())),
                )
        payload = {"done": True, "eval_count": 4, **choice}
        opener = Mock(return_value=io.BytesIO(json.dumps(payload).encode()))
        _, usage = chat(dict(CONFIG, protocol="ollama"), "prompt", opener)
        self.assertEqual(usage, {"completion_tokens": 4})
        self.assertEqual(opener.call_args.args[1], CONFIG["timeout_seconds"])

    def test_limit_closes_response_and_timeout_propagates(self):
        stream = io.BytesIO(b"x" * 9)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            chat(
                dict(CONFIG, max_response_bytes=8), "prompt", Mock(return_value=stream)
            )
        self.assertTrue(stream.closed)
        opener = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            chat(CONFIG, "prompt", opener)
        opener.assert_called_once()
