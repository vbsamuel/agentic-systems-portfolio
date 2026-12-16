"""Translate OpenAI chat completions and Ollama chat into a single text reply.

The caller supplies the complete URL. Requests do not stream, redirect, or
retry. The timeout applies to socket operations, not the entire workflow.
"""

import json
import subprocess
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from .http_integration import RejectRedirect

Opener = Callable[[Request, float], AbstractContextManager[BinaryIO]]


def open_chat(request: Request, timeout: float) -> AbstractContextManager[BinaryIO]:
    """Send a single request, refusing redirects even when no token is used."""
    return build_opener(ProxyHandler({}), RejectRedirect()).open(
        request, timeout=timeout
    )


def _request(config: dict[str, Any], protocol: str, prompt: str) -> Request:
    url = config["url"]
    endpoint = urlsplit(url)
    if (
        not endpoint.hostname
        or endpoint.username is not None
        or endpoint.fragment
        or not (
            endpoint.scheme == "https"
            or (
                endpoint.scheme == "http"
                and endpoint.hostname in {"127.0.0.1", "localhost", "::1"}
            )
        )
    ):
        raise ValueError(
            "model endpoint requires HTTPS or loopback HTTP without credentials or fragments"
        )
    body: dict[str, Any] = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": config["system_prompt"]},
            {"role": "user", "content": prompt},
        ],
    }
    options = {"temperature": 0}
    if "max_tokens" in config:
        limit = int(config["max_tokens"])
        if limit < 1:
            raise ValueError("max_tokens must be positive")
        options["num_predict" if protocol == "ollama" else "max_tokens"] = limit
    if protocol == "openai":
        body.update(options)
    elif protocol == "ollama":
        body.update(stream=False, options=options)
    else:
        raise ValueError("unsupported model protocol")
    headers = {"Content-Type": "application/json"}
    if token := config.get("token"):
        headers["Authorization"] = "Bearer " + token
    return Request(url, data=json.dumps(body).encode(), method="POST", headers=headers)


def _decode(
    protocol: str, raw: bytes, expected: str | None
) -> tuple[str, dict[str, Any]]:
    payload = json.loads(raw)
    if not isinstance(payload, dict) or "error" in payload:
        raise ValueError("invalid model response or provider error")
    if expected is not None and payload.get("model") != expected:
        raise ValueError("unexpected model identity")
    usage: dict[str, Any]
    if protocol == "ollama":
        if payload.get("done") is not True or payload.get("done_reason") == "length":
            raise ValueError("incomplete Ollama response")
        message = payload.get("message")
        usage = {
            target: payload[source]
            for source, target in (
                ("prompt_eval_count", "prompt_tokens"),
                ("eval_count", "completion_tokens"),
            )
            if source in payload
        }
    else:
        choices = payload.get("choices")
        if (
            not isinstance(choices, list)
            or not choices
            or not isinstance(choices[0], dict)
        ):
            raise ValueError("missing model choice")
        if choices[0].get("finish_reason") not in (None, "stop"):
            raise ValueError("incomplete model response")
        message = choices[0].get("message")
        usage = payload.get("usage", {})
    if not isinstance(usage, dict) or any(
        type(usage[key]) is not int or usage[key] < 0
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        if key in usage
    ):
        raise ValueError("invalid model usage")
    if protocol == "ollama" and len(usage) == 2:
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
    answer = message.get("content") if isinstance(message, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("empty model response")
    return answer, usage


def chat(
    config: dict[str, Any], prompt: str, opener: Opener = open_chat
) -> tuple[str, dict[str, Any]]:
    """Return text and observed usage from one size-limited chat response."""
    protocol = config.get("protocol", "openai")
    limit = config["max_response_bytes"]
    timeout = config["timeout_seconds"]
    if type(limit) is not int or not 0 < limit <= 16 * 1024 * 1024:
        raise ValueError("invalid max_response_bytes")
    if type(timeout) not in (int, float) or not 0 < timeout <= 3600:
        raise ValueError("invalid timeout_seconds")
    request = _request(config, protocol, prompt)
    local = (
        protocol == "openai"
        and config["url"] == "http://127.0.0.1:1234/v1/chat/completions"
        and Path("/usr/local/bin/local-model-chat").is_file()
    )
    if local:
        assert isinstance(request.data, bytes)
        payload = json.loads(request.data)
        payload["task"] = config.get(
            "task", (config.get("route") or {}).get("task", "chat")
        )
        result = subprocess.run(
            ["/usr/local/bin/local-model-chat", "chat"],
            input=json.dumps(payload).encode(),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode:
            raise ValueError(
                f"local admission or inference failed (exit {result.returncode})"
            )
        raw = result.stdout
    else:
        with opener(request, timeout) as response:
            raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("model response exceeds configured byte limit")
    return _decode(
        protocol, raw, config["model"] if local or config.get("route") else None
    )
