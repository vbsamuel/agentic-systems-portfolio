# Measuring local repair replay

Use [the benchmark CLI](tools/benchmark_replay.py) with an existing repair report whose digest you recorded separately. Keep both the original report and the receipt private until reviewed. A recorded failure is a valid workload when the replay checker can account for its events. The command measures the cost of interpreting those events. Completing a benchmark conveys no repair or release approval.

## Reproduce

From a clean checkout with the project Python environment active, set REPORT to a local JSON file and EXPECTED_SHA256 to the independently retained digest. The following POSIX shell commands keep output outside the source files. The example iteration count is a sampling choice.

```sh
(
set -eu
export PYTHONPATH=src
git rev-parse HEAD
git status --porcelain
mkdir -p artifacts/operator-runs
receipt=$(mktemp artifacts/operator-runs/benchmark.XXXXXXXX)
python3 -m tools.benchmark_replay "$REPORT" --sha256 "$EXPECTED_SHA256" --iterations 100 > "$receipt"
cat "$receipt"
printf 'Receipt %s\n' "$receipt"
)
```

Use a new process for a second run. Compare the input and output digests, source hashes and runtime identity. Record the clean revision, operating conditions and hardware alongside the receipts. Failure to produce a complete receipt blocks comparison. Verify the digest against the original record and inspect the local replay error before retrying. Preserve failed inputs for investigation. Never replace the trusted digest to make a changed file pass.

## Reading a receipt

- The input digest covers the exact file bytes, including newlines. The output digest covers compact JSON encoded as UTF-8 with sorted keys, ASCII escaping and no nonfinite numbers. An untimed warmup establishes the expected output. Each measured call must reproduce it and leave the canonical input unchanged.
- The first pass measures elapsed nanoseconds with perf_counter_ns and process CPU nanoseconds with process_time_ns. CPU includes the two wall-clock reads. Very short calls can consume less than a clock tick. Reading the file, parsing, warmup and digest comparisons are outside those timings.
- A second pass starts and stops tracemalloc around each call to measure peak traced Python allocation in bytes, including the returned object. It excludes preloaded input and does not measure process RSS, GPU use or all native allocations. Existing tracing blocks the run.
- Summary fields report minimum, median, nearest-rank p95 and maximum. Recompute p95 by sorting the raw samples and selecting the one-based rank ceil(0.95 × sample count). Repeated calls share interpreter caches, scheduler noise and garbage collection. Compare distributions for the same workload and runtime.
- The [implementation limits](tools/benchmark_replay.py) cap input at 8 MiB and each pass at 10,000 iterations. For N iterations, the sampler makes 2N + 1 replay calls, retains O(N) measurements and spends O(N log N) on summary sorting. Canonicalization and replay also depend on report size and structure. Use trusted local files and an external job deadline for batch runs.

A second receipt can establish repeatability across reads of retained bytes. It cannot establish provenance, persistence after a storage failure, candidate availability, live inference cost, validation latency or production throughput. Independently inspect the actual Git repository for candidate durability. No network call, worktree edit or model inference is part of this benchmark.

Run the [sampler tests](tests/test_benchmark.py) with `PYTHONPATH=src python3 -m unittest discover -s tests -p test_benchmark.py`. These isolate statistics, input rejection and drift detection. Their temporary data provides no operational measurements.
