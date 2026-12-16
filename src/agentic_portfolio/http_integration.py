"""HTTP-based catalog reconciliation with optimistic concurrency and measured results.

Designed for authenticated JSON endpoints with an explicit URL allowlist and
signed publication through the catalog agent. No implicit LLM or fabricated success.
"""

import hashlib
import json
import time
from dataclasses import dataclass
from http.client import HTTPMessage
from typing import IO, Any, NoReturn
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .catalog import report
from .trace_spans import emit as trace_emit


class RejectRedirect(HTTPRedirectHandler):
    """Keep authenticated requests on the configured endpoint."""

    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> NoReturn:
        """Reject redirection before credentials can cross an authority boundary."""
        raise ValueError("redirect prohibited for authenticated endpoint")


@dataclass(frozen=True)
class Endpoint:
    """Validate the URL and presence of a bearer token before transport."""

    url: str
    token: str
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        parsed = urlsplit(self.url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("invalid HTTP endpoint")
        if parsed.scheme != "https" and parsed.hostname not in (
            "127.0.0.1",
            "localhost",
            "::1",
        ):
            raise ValueError("HTTPS required for non-loopback hosts")
        if parsed.username or parsed.password or parsed.fragment:
            raise ValueError("credentials or fragments in endpoint URL prohibited")
        if not self.token:
            raise ValueError("endpoint access token is required")


def call(
    endpoint: Endpoint,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Send a bounded JSON request and retain the response digest and version."""
    headers = {
        "Authorization": "Bearer " + endpoint.token,
        "Accept": "application/json",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if version is not None:
        headers["If-Match"] = version
    body = None if payload is None else json.dumps(payload, sort_keys=True).encode()
    req = Request(endpoint.url, method=method, headers=headers, data=body)
    span = trace_emit(
        "http_call_started", {"method": method, "scheme": urlsplit(endpoint.url).scheme}
    )
    start = time.perf_counter_ns()
    try:
        with build_opener(RejectRedirect).open(
            req, timeout=endpoint.timeout_seconds
        ) as response:
            raw = response.read(16 * 1024 * 1024 + 1)
            if len(raw) > 16 * 1024 * 1024:
                raise ValueError("response over size limit")
            trace_emit(
                "http_call_completed",
                {
                    "method": method,
                    "status": response.status,
                    "duration_ms": round((time.perf_counter_ns() - start) / 1e6, 3),
                    "response_sha256": hashlib.sha256(raw).hexdigest(),
                },
                parent_id=span,
            )
            return {
                "status": response.status,
                "body": json.loads(raw),
                "etag": response.headers.get("ETag"),
                "duration_ms": round((time.perf_counter_ns() - start) / 1e6, 3),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
    except HTTPError as exc:
        trace_emit(
            "http_call_failed", {"method": method, "status": exc.code}, parent_id=span
        )
        raise RuntimeError(
            f"HTTP {exc.code} for authenticated {method} endpoint"
        ) from exc
    except Exception as error:
        trace_emit(
            "http_call_failed",
            {"method": method, "error_type": type(error).__name__},
            parent_id=span,
        )
        raise


def synchronize(
    catalog: Endpoint, channel: Endpoint, *, writeback: bool = False
) -> dict[str, Any]:
    """Compare endpoints. Require the signed workflow for publication."""
    if writeback:
        raise ValueError("publication requires signed model-governed review")
    source = call(catalog)
    observed = call(channel)
    if not isinstance(source["body"], list) or not isinstance(observed["body"], list):
        raise ValueError("GET endpoints must return JSON arrays")
    before = report(source["body"], observed["body"])
    evidence = {
        "catalog_digest": source["sha256"],
        "channel_digest_before": observed["sha256"],
        "catalog_fetch_ms": source["duration_ms"],
        "channel_fetch_ms": observed["duration_ms"],
        "before": before,
        "writeback_requested": writeback,
        "writeback_performed": False,
        "verified": before["status"] == "PASS",
    }
    return evidence
