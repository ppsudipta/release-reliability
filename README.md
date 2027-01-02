# HTTP Release Gate

**Would this pull request let a previously blocked release pass?** Review release policy changes offline, replay the same k6 results under both rules, and reproduce which old requirement would block an example. HTTP Release Gate is a lightweight release-policy review and CI validation tool. Our longer-term direction is release policy intelligence.

A checkout team tightens p95 from 250 to 200 ms but accidentally removes its p99 limit. In the [20-request checkout example](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md), all requests succeed. The same run goes from **BLOCK to PASS** because p99 reaches 751 ms. Restore the 400 ms limit and it blocks again.

![Recorded v1.1.0 checkout fixture summary: 20 successful requests, p99 751.05 ms. Original policy BLOCK, proposed policy PASS after removing the p99 limit, restored limit BLOCK.](https://raw.githubusercontent.com/ppsudipta/HTTP-Release-Gate/v1.2.0/docs/policy-review-preview.png)

This graphic summarizes the [recorded fixture](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md#replay-the-same-measurements), not a production benchmark. Try the separate synthetic demonstration:

```sh
python -m pip install http-release-gate==1.2.0
http-release-gate review demo
```

This offline demo generates examples and intentionally exits **1** for review. Exit 0 means no relaxation was found in a bounded search. It cannot approve a deployment. Exit 2 means invalid or unsupported input.

[Replay recorded k6 data or review YAML](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md) · [Compare tools](#how-is-it-different-from-k6) · [Road to v2.0](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/ROADMAP.md)

You can also check a live local API for unexpected responses, errors and slow requests before deployment.

[![Sponsor this project](https://raw.githubusercontent.com/ppsudipta/HTTP-Release-Gate/main/docs/sponsor.svg)](https://github.com/sponsors/ppsudipta)

**[v1.2.0](https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v1.2.0)** adds historical k6 replay, multi-endpoint policy review, signed evidence verification and live request warm-up. See the [release notes](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/CHANGELOG.md#120---2027-01-02) and [upgrade instructions](#upgrade-to-v120).

[FAQ and k6 comparison](#faq) · [Support](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/SUPPORT.md)

## GitHub Actions

Start your API on the same Linux runner with Python 3.10+ and Bash. A port and one route are enough.

```yaml
- uses: ppsudipta/HTTP-Release-Gate@v1.2.0
  with:
    port: '8001'
    route: '/products.json?limit=5'
```

By default, at least 19 of 20 requests must return HTTP 200 with a complete, bounded response. Add `require-key: products` to catch an HTML login page and `max-p95-ms: '250'` to catch a slowdown. A block fails the step. Make deployment depend on success.

Set `enforce: 'false'` to try a policy in warning mode. A failed check reports **WOULD BLOCK** and keeps `decision=block`. Invalid settings still fail the step. For a temporary trial in a job that cannot deploy, see [step-level `continue-on-error`](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#trial-with-github-actions-continue-on-error).

**[Copy a complete workflow](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/examples/github-actions.yml)** into `.github/workflows/api-check.yml`. It starts a sample JSON service and checks it. Run it from Actions or open a pull request.

### Historical live-check walkthrough

These original visuals demonstrate a live HTTP latency check, not the newer offline policy-review workflow. Keep them as reference material until current reproducible screenshots are available.

![Historical live-check example: both checks returned HTTP 200 on all 20 requests. The first passed at 0.54 ms p95 and the second exceeded the 250 ms limit at 400.64 ms.](https://raw.githubusercontent.com/ppsudipta/HTTP-Release-Gate/main/docs/latency.png)

[View the live-check comparison](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/latency.png) · [Watch the v0.7.0 CI walkthrough](https://github.com/ppsudipta/HTTP-Release-Gate/releases/download/v0.7.0/latency.gif)

## Try it locally

Install [HTTP Release Gate from PyPI](https://pypi.org/project/http-release-gate/) with [pipx](https://pipx.pypa.io/) and Python 3.10 or newer. These two checks start their own local service.

```sh
pipx install http-release-gate
http-release-gate --demo healthy --format text
http-release-gate --demo login --format text --html login.html
```

The first check passes. The second blocks an HTTP 200 login page and exits with code 1 because the API promised JSON. Open `login.html` to inspect the failed requests. Use a fresh filename each time.

To check your own service on 127.0.0.1, change the port, route and expected JSON key.

```sh
http-release-gate --port 8001 --route '/products?limit=5' --require-key products
```

## Generate a policy

Run `http-release-gate init` for guided setup, or use these commands in a project with an OpenAPI file. With `--from-postman collection.json` they start from a [Postman collection](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#start-from-a-postman-collection) instead.

```sh
http-release-gate init --from-openapi openapi.json --port 8001
http-release-gate --validate-config gate.yml
```

Review the generated GET routes before starting your local test API. The first two commands send no traffic. When the API is ready, run `http-release-gate --config gate.yml --report-only --format text`.

For a products endpoint that should always return at least one item, check the media type, JSON structure and array length together.

```sh
http-release-gate --port 8001 --route /products --expect-content-type application/json \
  --require-key data.products --min-items 1
```

## Catch a response change

To catch response drift without writing per-field assertions, record the field names and types from your main branch and check pull requests against that file:

```sh
http-release-gate --port 8001 --route /api/products --samples 1 --save-shape shape.json
http-release-gate --port 8001 --route /api/products --check-shape shape.json
```

For a CI job summary, use `--format markdown`. To check status without reading a response body, use `--method HEAD`.

See the [full CLI & YAML reference](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md) for `--expect-status`, `--keep-alive`, `--ignore-field`, YAML suites, and HTML/JUnit reports.

For a standalone download, get [release-check.pyz](https://github.com/ppsudipta/HTTP-Release-Gate/releases/download/v1.2.0/release-check.pyz) and run `python3 release-check.pyz --demo healthy`. The [GitHub release](https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v1.2.0) includes the wheel and checksums.

## Upgrade to v1.2.0

Use the command for your installation method.

| Installation | Upgrade |
| --- | --- |
| pip in a virtual environment | `python -m pip install --upgrade http-release-gate==1.2.0` |
| pipx | `pipx install --force http-release-gate==1.2.0` |
| GitHub Actions | Set `uses: ppsudipta/HTTP-Release-Gate@v1.2.0` or pin the reviewed release commit. |
| Docker | `docker pull ppsudipta/http-release-gate:1.2.0` |

Check the CLI with `http-release-gate --version`. If you copied a policy-review workflow, review the [updated examples](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/examples/README.md) before replacing it. Upgrading the CLI leaves your workflows and repository rules unchanged.

## Choose your next check

- [Check multiple endpoints with YAML, assert JSON values and export JUnit](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#check-multiple-endpoints) · [Starter config](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/examples/starter-gate.yml)
- [Troubleshooting (PATH, pipx, connection errors, protected `/ready`)](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/troubleshooting.md)
- [Catch a FastAPI login page that returns HTTP 200](https://github.com/ppsudipta/HTTP-Release-Gate/tree/v1.2.0/examples/fastapi)
- [Check a Laravel API](https://github.com/ppsudipta/HTTP-Release-Gate/tree/v1.2.0/examples/laravel)
- [Use a private API, verified HTTPS or a JSON POST](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#requests)
- [Set limits, read exit codes or compare two builds](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md)
- [Calculate a p95 latency budget with synthetic samples](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/latency-budget.md)
- [Reproduce a slow HTTP 200 with Node.js](https://github.com/ppsudipta/HTTP-Release-Gate/tree/v1.2.0/examples/node)
- [Check a Kubernetes pod or use GitLab and Jenkins](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/examples/README.md) · [Docker](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#docker) · [Prometheus and Grafana](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/prometheus.md)
- [Generate a policy or GitHub Actions workflow](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#generate-a-policy)
- [Compare saved reports offline](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#compare-saved-reports)
- [Run the Docker Compose example](https://github.com/ppsudipta/HTTP-Release-Gate/tree/v1.2.0/examples/compose) · [Docker Hub image](https://hub.docker.com/r/ppsudipta/http-release-gate)
- [Check concurrent requests, p99 and error budgets](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#bounded-concurrency-and-error-budgets)

## FAQ

### What does HTTP Release Gate do?

It reviews policy changes offline and evaluates saved k6 data. In live mode it sends a small set of HTTP requests to a local service and returns `pass` or `block` against your rules. For example, a checkout API can return HTTP 200 with a login page. Requiring an `order_id` JSON field catches that mistake.

### When should I use it?

Run it in CI after starting your application and before deploying it. Use it to catch changes in response data, error rate or latency. Start in [report-only mode](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/usage.md#report-only-mode) while you tune the limits.

### What are its limits?

The live check targets `127.0.0.1` and samples up to 100 requests per check. Concurrency is limited to eight workers on a single GET route. A passing sample cannot establish production capacity. Your pipeline handles deployment and rollback.

### How is it different from k6?

Both projects can block CI on latency or error thresholds. Choose the question you need to answer.

| Question | Tool or command |
| --- | --- |
| Does my API handle this traffic pattern within budget? | [k6 scenarios](https://grafana.com/docs/k6/latest/using-k6/scenarios/) and [thresholds](https://grafana.com/docs/k6/latest/using-k6/thresholds/) |
| Is the endpoint still working over time? | An API monitor such as SolidPing |
| Did an API specification change break compatibility? | A specification comparison tool such as [oasdiff](https://www.oasdiff.com/) |
| Did the build get slower? | `http-release-gate compare` with two saved build reports |
| Would a change to our rules accept a previously blocked case? | `http-release-gate review` with two policies and optional k6 evidence |
| Does one policy accept this saved k6 run? | `http-release-gate evaluate` with JSON and optional JUnit output |

Keep your existing k6 test. Review supports a [limited set of thresholds, for all requests or one group, and YAML budgets and response checks](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md). The new commands run through the CLI. The composite Action runs live checks.

[Get help or report a problem](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/SUPPORT.md)

## Project direction

Version 1.2 includes [policy history, coverage, guardrails, exceptions and audit records](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md). Optional [GitHub workflow examples](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md#decide-on-single-findings-in-a-pull-request) let reviewers decide on individual findings, record decisions and configure a required check. These workflows need explicit setup. A policy review alone never authorizes deployment.

The [roadmap](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/ROADMAP.md#governance-and-optional-dashboard-workstreams) tracks stronger verification of reviewer decisions and an optional dashboard. See [performance engineering](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/performance.md) for benchmark methodology.

## Contribute

[Pick a first issue](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) or [help with an integration](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22). Comment on the issue before starting. The [contributing guide](https://github.com/ppsudipta/HTTP-Release-Gate/blob/main/CONTRIBUTING.md) shows how to run the tests locally.

Tried it in a local demo or an authorized CI project? [Share a reproducible, sanitized screenshot or result](https://github.com/ppsudipta/HTTP-Release-Gate/issues/166). We welcome measured examples and clearly labelled synthetic cases, with permission before republishing.

If HTTP Release Gate helped you catch a regression, you can [star the project](https://github.com/ppsudipta/HTTP-Release-Gate) or [sponsor its maintenance](https://github.com/sponsors/ppsudipta).

[![CI](https://github.com/ppsudipta/HTTP-Release-Gate/actions/workflows/release-reliability-tests.yml/badge.svg?branch=main)](https://github.com/ppsudipta/HTTP-Release-Gate/actions/workflows/release-reliability-tests.yml) · [GitHub Marketplace](https://github.com/marketplace/actions/http-release-gate-by-sudipta) · [MIT license](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/LICENSE)
