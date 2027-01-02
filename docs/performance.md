# Performance engineering

HTTP Release Gate is designed to minimize the cost of obtaining a dependable release decision. Speed and low resource use are objectives, while correctness, privacy and predictable behavior remain requirements.

## What to measure

| Area | Measurement |
| --- | --- |
| Cold CLI startup | Wall-clock time from invocation to a local, no-network command completing (for example `--version`). |
| Policy validation | End-to-end time to validate representative one-route and 20-endpoint policies offline, including startup. |
| Request execution | Wall time, attempts completed, concurrency bound and measured latency on a controlled loopback fixture. |
| Report generation | Time and output size for text, versioned JSON and HTML reports from identical measurements. |
| Resource use | Peak resident memory, Python allocation peaks (label the method separately), CPU time and published artifact sizes. |
| Historical replay and mutation testing | Per-run and aggregate time, peak memory, report size and bounded work; preserve results against a single-run reference. |

Initial engineering goals are low startup overhead, fast offline validation, bounded concurrency with no unintended requests or retries, and efficient report serialization. A sub-100 ms cold CLI startup and validation of a small policy are aspirational reference-runner targets, not measured results or universal guarantees. Establish a baseline before enforcing numerical speed budgets.

## Existing evidence-parsing measurement

The v1.2.0 parser optimization ([#136](https://github.com/ppsudipta/HTTP-Release-Gate/issues/136)) reports a synthetic 10,000-sample, 29.6 MiB k6 run taking 0.55 s and 3 MiB of traced Python allocation peak, compared with 0.74 s and 32.8 MiB before the change. This is the contributor's documented benchmark, not a universal or independently reproduced speed guarantee. See the [method and limits](policy-review.md#use-your-own-k6-data) and run `python tools/benchmark_evidence.py` from a source checkout. Startup and policy validation baselines remain tracked in [#135](https://github.com/ppsudipta/HTTP-Release-Gate/issues/135).

## Reproducibility

- Record the exact commit, Python version, operating system, CPU, memory and environment.
- Use the same synthetic loopback fixture, request counts, configured concurrency, response size and policy on both revisions.
- Run repeated trials with warm-up separated from measurement; publish the sample count, median and tail latency.
- Measure process-level time separately from API response latency. Use no-network commands for isolated CLI and validation measurements.
- Include both healthy and blocked cases. Verify request counts and decisions, not only speed. Run workloads within supported limits.
- Store sanitized aggregate measurements only; never include credentials, real payloads or internal hostnames.

## Offline baseline

Run from the repository root with Python 3.10+ and the project's PyYAML dependency installed.

```sh
python -m tools.benchmark > baseline.json
python -m unittest discover -s tests -p test_benchmark.py
```

In a source archive, add `--revision` with the full 40-character commit ID. A checkout defaults
to HEAD. Keep the runtime files at that revision unchanged. Use `--trials 1` for a smoke check
and the default 20 for comparisons. The script creates temporary synthetic inputs, sends no
requests, and prints aggregate JSON. It discards two warm-ups per case. Median and nearest-rank
p95 are in milliseconds. With 20 trials, p95 is the 19th sorted value.

- `cli_wall` measures fresh Python processes from launch through output collection and exit.
  OS caches can remain warm. Validation checks the exact route count. Each k6 review compares
  a 200 ms p95 limit with itself (exit 0) or with 250 ms (exit 1). The second case must show a
  `NEWLY_ACCEPTED` example changing BLOCK to PASS for the requested sample count.
- `review_cpu` measures process CPU time for the same comparisons with pre-parsed policies.
  Both loops check results after stopping the clock, including on warm-ups. Sample counts
  describe the offline policy search. There is no k6 process or network traffic.

One local run used runtime revision `ecb1febaa056fc6433722dd860ef2d3417dca366`,
Python 3.12.16, PyYAML 6.0.5 and Linux x86-64. The container had a four-CPU quota and
3 GiB memory limit. The host values visible to Python (32 logical CPUs, 15,867 MiB)
can differ from container limits. Record these limits separately when comparing runs.

| Workload | CLI median / p95 (ms) | Review CPU median / p95 (ms) |
| --- | ---: | ---: |
| Version | 244.614 / 307.066 | — |
| Validate 1 route | 263.368 / 317.420 | — |
| Validate 20 routes | 244.575 / 318.110 | — |
| Unchanged, 20 samples | 222.952 / 234.761 | 0.194 / 0.220 |
| Unchanged, 1,000 samples | 273.793 / 338.460 | 1.199 / 1.238 |
| Unchanged, 10,000 samples | 267.643 / 353.353 | 3.586 / 7.135 |
| Relaxed, 20 samples | 244.339 / 354.927 | 1.129 / 1.279 |
| Relaxed, 1,000 samples | 255.536 / 321.922 | 1.364 / 1.424 |
| Relaxed, 10,000 samples | 249.684 / 310.615 | 8.037 / 11.405 |

Here the cost of starting the CLI masks much of the increase in review CPU time.
Re-run on the same machine and compare like workloads. These figures set no CI budget.

## Optimization and regression review

Profile before changing the implementation. Prefer improvements that preserve existing behavior and avoid new runtime dependencies. Evaluate connection reuse, bounded parallelism, serialization and parsing changes with deterministic functional tests as well as performance measurements.

Use a dedicated, clearly described benchmark environment where feasible. Hosted CI timings may vary, so calibrate regression thresholds against a recorded baseline and investigate noisy results rather than treating a single slow run as definitive.

Publish actual measured results with their method and scope. Compare equivalent workloads and disclose important differences; avoid claiming a universal speedup or naming a fastest tool without supporting data.

For historical replay ([#157](https://github.com/ppsudipta/HTTP-Release-Gate/issues/157)) and policy mutation testing ([#159](https://github.com/ppsudipta/HTTP-Release-Gate/issues/159)), benchmark total work and enforce aggregate limits; individually valid inputs must not permit unbounded work. These features are not yet shipped.

See the [roadmap](../ROADMAP.md) for the broader engineering direction toward v2.0.
