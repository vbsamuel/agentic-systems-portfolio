"""Measure deterministic replay of an existing, digest-pinned local repair report."""

import argparse
import hashlib
import json
import platform
import re
import statistics
import sys
import time
import tracemalloc
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn

MAX_BYTES = 8 * 1024 * 1024
MAX_ITERATIONS = 10000
Report = dict[str, Any]


def summarize(samples: list[int]) -> dict[str, int | float]:
    """Compute range, median and nearest-rank 95th percentile in the input units."""
    if not samples:
        raise ValueError("statistics require at least one sample")
    values = sorted(samples)
    return {
        "min": values[0],
        "median": statistics.median(values),
        "p95": values[(95 * len(values) - 1) // 100],
        "max": values[-1],
    }


def _unique(pairs: list[tuple[str, Any]]) -> Report:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate report field")
    return result


def _invalid_number(_: str) -> NoReturn:
    raise ValueError("nonfinite number in report")


def load_report(path: Path, expected: str) -> tuple[Report, int]:
    """Read a bounded regular file and verify exact bytes before decoding JSON."""
    if not re.fullmatch("[0-9a-fA-F]{64}", expected):
        raise ValueError("expected a SHA-256 digest")
    if not path.is_file():
        raise ValueError("expected a regular file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("report exceeds byte limit")
    if hashlib.sha256(raw).hexdigest() != expected.lower():
        raise ValueError("report digest mismatch")
    report = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number
    )
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    return report, len(raw)


def _digest(value: Report) -> str:
    canonical = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def measure(
    report: Report, iterations: int, operation: Callable[[Report], Report]
) -> Report:
    """Time replay and trace Python allocation in separate passes, rejecting drift."""
    if not 1 <= iterations <= MAX_ITERATIONS:
        raise ValueError("iteration count outside supported range")
    if tracemalloc.is_tracing():
        raise ValueError("disable existing allocation tracing")
    before = _digest(report)
    expected = _digest(operation(report))

    def check(output: Report) -> None:
        if _digest(report) != before:
            raise ValueError("replay changed its input")
        if _digest(output) != expected:
            raise ValueError("replay output drift")

    if _digest(report) != before:
        raise ValueError("warmup changed its input")
    samples: dict[str, list[int]] = {
        "wall_ns": [],
        "cpu_ns": [],
        "peak_python_bytes": [],
    }
    for _ in range(iterations):
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        output = operation(report)
        wall = time.perf_counter_ns() - start
        used = time.process_time_ns() - cpu
        check(output)
        samples["wall_ns"].append(wall)
        samples["cpu_ns"].append(used)
        del output

    for _ in range(iterations):
        tracemalloc.start()
        try:
            output = operation(report)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        check(output)
        samples["peak_python_bytes"].append(peak)
        del output
    return {
        "iterations_per_pass": iterations,
        "output_sha256": expected,
        "samples": samples,
        "summary": {name: summarize(values) for name, values in samples.items()},
    }


def main() -> int:
    """Print a private measurement receipt or stop without reporting partial results."""
    from agentic_portfolio import repair_replay
    from agentic_portfolio.repair_replay import replay

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--iterations", type=int, required=True)
    args = parser.parse_args()
    stage = "reading the pinned report"
    try:
        data, size = load_report(args.report, args.sha256)
        stage = "identifying the runtime and sources"
        receipt = {
            "scope": "local_in_memory_replay",
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "input_sha256": args.sha256.lower(),
            "input_bytes": size,
            "runtime": {
                "implementation": platform.python_implementation(),
                "python": platform.python_version(),
                "os": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "python_sha256": hashlib.sha256(
                    Path(sys.executable).read_bytes()
                ).hexdigest(),
                "wall_resolution_seconds": time.get_clock_info(
                    "perf_counter"
                ).resolution,
                "cpu_resolution_seconds": time.get_clock_info(
                    "process_time"
                ).resolution,
            },
            "benchmark_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "replay_sha256": hashlib.sha256(
                Path(repair_replay.__file__).read_bytes()
            ).hexdigest(),
        }
        stage = "measuring deterministic replay"
        receipt.update(measure(data, args.iterations, replay))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        OverflowError,
    ) as exc:
        print(
            f"Benchmark blocked while {stage} ({type(exc).__name__}). Verify the input digest, environment and iteration range before retrying.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
