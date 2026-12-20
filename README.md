# Release reliability gate — a local SRE lab

[![CI](https://github.com/ppsudipta/release-reliability/actions/workflows/release-reliability-tests.yml/badge.svg?branch=main)](https://github.com/ppsudipta/release-reliability/actions/workflows/release-reliability-tests.yml) · [Portfolio](https://ppsudipta.github.io/)

An independent, reproducible experiment: readiness probes alone cannot tell us whether a release is serving successful requests. This lab uses a **real HTTP server bound to 127.0.0.1**, scripted synthetic failures and a small request-success gate. It needs only Python 3.10+ and never calls AWS, a hosted API or a model.

## System overview

```mermaid
flowchart TD
A[Measure baseline] --> B{Pass?}
B -->|No| C[Abort]
B -->|Yes| D[Measure candidate]
D --> E{Ready and at least 95% successful?}
E -->|Yes| F[Promote]
E -->|No| G[Roll back]
G --> H[Verify recovery]
```

[View the release-gate evidence on the portfolio](https://ppsudipta.github.io/#lab-release-reliability) · [Inspect the measured HTTP results](https://github.com/ppsudipta/release-reliability/releases/download/v0.1.0/result.json)

## Decision record

**Problem:** A candidate can pass readiness checks while intermittently returning HTTP 503. A rollout should be judged on request outcomes as well as readiness.

**Decision:** Compare a known-good baseline and a candidate over 20 requests each. Require both readiness HTTP 200 and at least 95% observed request success (at most one failure in 20). A failed baseline aborts evaluation. A failed candidate switches the in-process release back to stable and runs another independent 20-request measurement. A healthy candidate is promoted.

**Trade-off:** A small deterministic sample makes the mechanism easy to reproduce and test, but says nothing about production availability, load capacity, long-term SLO compliance or statistical confidence. A real delivery platform would use representative traffic, time windows, latency/error signals, minimum volume, traffic isolation and human-controlled rollback policy.

## Run on your machine

From the repository root:

```bash
git clone https://github.com/ppsudipta/release-reliability.git
cd release-reliability
python3 release_lab.py --scenario regression
python3 release_lab.py --scenario healthy
python3 -m unittest discover -s tests -v
```

No pip install, Docker, AWS account, credentials, infrastructure apply or external network access is required. The server chooses an ephemeral local port and shuts down when the command finishes.

## Expected evidence

The regression injects three synthetic 503 responses while the readiness endpoint remains healthy. The following counts are reproducible, not production metrics.

| Phase | Successful requests | Failed requests | Observed success | Decision |
|---|---:|---:|---:|---|
| Baseline | 20 | 0 | 100% | Evaluate candidate |
| Candidate | 17 | 3 | 85% | Reject candidate |
| Recovery | 20 | 0 | 100% | Recovery verified |

The healthy scenario produces 20/20 successful candidate requests and promotes. The CLI emits a JSON report; its exit status is nonzero if the expected decision or recovery verification fails. The tests check exact budget boundaries, readiness failure, transport failure, invalid samples, actual loopback endpoints, promotion and rollback.

## Boundaries

- This is a local release **simulation** with actual HTTP request measurements, not a deployment controller or production performance benchmark.
- The HTTP service is deliberately minimal; there is no external traffic, authentication, Kubernetes cluster, concurrent load or persistent state.
- The 95% threshold is a sample gate, not a production SLO. A passing short window does not imply long-term reliability.
- Switching the in-process release simulates rollback. Production rollback must account for schema changes, irreversible side effects and compatibility.
- CI runs the offline unit tests and both scenarios; it never deploys resources.


## Recorded loopback exercise

The public portfolio shows the release-gate result without a required download. `record_walkthrough.py` uses the real local service, records the HTTP responses as they arrive, and exports a 1080p video. For a recording run, install Playwright and Chromium (`python -m pip install playwright && python -m playwright install chromium`), install ffmpeg, and run `python record_walkthrough.py`. Regular CI still tests the gate and uploads measured JSON; recording is available via workflow dispatch. This is synthetic local traffic, not production telemetry.
