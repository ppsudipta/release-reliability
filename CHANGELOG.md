# Changelog

Notable changes to HTTP Release Gate.

## [Unreleased]

## [1.2.0] - 2027-01-02

Review a proposed policy against past k6 runs, check multiple YAML endpoints and verify signed evidence. Live checks gain warm-up requests, phase timings and per-attempt deadlines. Existing live checks keep their defaults.

- Use `--json-pointer` to check nested values and `--match-header` to compare a response header with a selected JSON string. Pass custom work-request headers from environment variables with `--header-env`.
- Run `python -m tools.benchmark` from a checkout to measure CLI startup, policy validation and offline review. The source archive includes k6 replay data, verification inputs and report fixtures.
- Compare native JSON and JUnit suite reports offline with `reconcile`. The [JUnit inventory example](examples/junit-inventory/README.md) shows how two green runs with equal totals can cover different checks.
- Add opt-in `--warm-up N` for a single GET check: send up to 20 requests after readiness and before the samples. Their outcomes and durations are reported apart and never enter the success rate, p95 or p99. A failed warm-up blocks with `warm_up_failed` and skips the samples.
- Add opt-in `--deadline-ms` for a single GET route: end each attempt after this many milliseconds in total, however often a slow response sends a few bytes. An expired attempt is `deadline_exceeded`, counts with its full duration and is not retried.
- Add an optional `readiness` section to YAML policies: wait for the service once, with bounded retries, before the first measured request. If it never succeeds, the suite is blocked and no endpoint is requested. Policies without the section keep their output. See [wait for startup once](docs/usage.md#wait-for-startup-once).
- Add opt-in `--phase-timings` for a live check: JSON and text show how long connecting, the TLS handshake, sending, waiting for the first byte, the headers, the body and its validation took, each with its number of observations. Total durations, p95 and decisions stay as they are. See [where the time goes](docs/usage.md#see-where-the-time-goes).
- Export Prometheus metrics for a YAML suite with `--config gate.yml --format prometheus`: the overall decision, and the decision, success rate and p95 of each endpoint by its position in the policy. The metrics of a single check are unchanged.
- Show the measured p95 and its limit in one panel of the [Grafana dashboard](monitoring/README.md), with a local example of both a check with a limit and one without. Without a limit no line is drawn for it.
- Add opt-in `--stop-when-impossible`: stop scheduling samples once `--min-pct` is mathematically unreachable, drain in-flight attempts, and report requested/completed/skipped counts with partial statistics. Not available with p95, p99, error-budget or baseline checks.
- List what the Docker image holds in an SPDX SBOM. The publishing workflow ties it to the image digest and the release commit, checks both before the push and pushes exactly the tested image. `tools/verify_sbom.py` repeats the check offline. See [the SBOM of the image](docs/usage.md#check-the-images-sbom).
- Show the result of the [GitLab example](examples/README.md) in the pipeline's **Tests** tab and in merge requests: the job declares its JUnit file as a report, also after a block.
- Show the result of the [Jenkins example](examples/README.md) in the **Test Result** of the build with the `junit` step, also after a block. The exit code and the archived files are unchanged.
- Generate a starter policy from a local Postman Collection v2.1 file with `init --from-postman`. Requests with authentication, scripts, bodies, query data or variables are skipped and counted by reason. See [start from a Postman collection](docs/usage.md#start-from-a-postman-collection).
- Add a [JSON Schema for `gate.yml`](docs/usage.md#editor-completion-and-validation) so editors can suggest keys and flag mistakes. Tests hold it to the parser.
- Add `--markdown` to `review`: a summary for a CI job page that keeps the recorded run and synthetic cases apart, with an [example workflow](examples/github-policy-review.yml) for pull requests. See [the result on a job page](docs/policy-review.md#show-the-result-on-a-ci-job-page).
- Add `--format json-v1` to `review`: a versioned report with a [JSON Schema](docs/policy-review-v1.schema.json) and separate `recorded` and `synthetic` fields. `--json` is unchanged. See [read the result in another tool](docs/policy-review.md#read-the-result-in-another-tool).
- List every weakened rule of an endpoint in the JSON reports of `review gate`: `weakened` has each check that is looser, gone or not comparable, also where the search shows a case for another one only. See [every weakened rule](docs/policy-review.md#every-weakened-rule).
- Add an [example workflow](examples/github-policy-approvals.yml) in which trusted reviewers approve or reject each weakened rule of a changed `gate.yml` with comments on the pull request. A new commit asks again. It is no required check and authorizes no deployment. See [decide on single findings](docs/policy-review.md#decide-on-single-findings-in-a-pull-request).
- Compare the policy that a merge leaves in that workflow: a pull request that is behind the default branch no longer gets a finding for a limit that the default branch tightened since. A merge conflict in `gate.yml` gives no state.
- Keep a record of the decisions in that workflow: who approved, rejected or revoked which finding and when, and what a new commit, an edit or a deletion made of it. Each run continues the file in an artifact and changes no entry. A rejection that was deleted or edited away revives no earlier approval, and a missing record is told apart from an empty history. It has a [JSON Schema](docs/policy-decisions-v1.schema.json), and `python3 -m tools.decision_record FILE` prints it. Copies of the workflow need the new version. See [keep a record of the decisions](docs/policy-review.md#keep-a-record-of-the-decisions).
- Add an optional [example workflow](examples/github-policy-required.yml) with a commit status that a ruleset can require: it is a success only when no rule of `gate.yml` is weaker or reviewers approved each finding, and when `guardrails.yml` of the default branch is not violated. A missing, failed or outdated evaluation leaves the merge blocked. Exit codes stay as they are. See [require the decisions before a merge](docs/policy-review.md#require-the-decisions-before-a-merge).
- Let teams decide on findings in both workflows: `.github/policy-reviewers.yml` can say how many people of which team each weakened check needs, for any number of repositories in one file. An author never counts, a team member who can no longer write to the repository approves nothing, and an approval in one repository is none in another. A list with only `reviewers:` works as before. See [let teams decide](docs/policy-review.md#let-teams-decide).
- Compare what the merge leaves in the example workflows for [`review`](examples/github-policy-review.yml), [`review history`](examples/github-policy-history.yml) and [`review coverage`](examples/github-policy-coverage.yml) too, so that a pull request that is behind is not blamed for a change of its base. Copies of these files need the new version.
- Find sample-count changes in `review` that hide a late failure or a late slow response: when the two counts differ, the search also places the adverse samples last. JSON examples have a new `failed_ranges` field with the position of each failure. See [how to read an example](docs/policy-review.md#replay-the-same-measurements).
- Review and evaluate k6 thresholds for one group of requests, such as `http_req_duration{name:checkout}`, with the expected number of requests in `--group checkout=20`. JSON has the measurements of each group in `groups`, and no report has its name. See [thresholds for one group of requests](docs/policy-review.md#thresholds-for-one-group-of-requests).
- Review `expect-status`, `expect-content-type`, `require-header` and `require-key` in `review gate`: a weakened check gets a synthetic response that only the old policy blocks, read by the same classifier as a live check. JSON has a new `response_examples` list. See [response checks](docs/policy-review.md#response-checks).
- Review `expect-type`, `min-items` and `max-items` in `review gate` too: a removed `min-items: 1` gets a synthetic empty list that only the old policy blocks. `expect-json` still exits 2. See [response checks](docs/policy-review.md#response-checks).
- Add opt-in `--manifest FILE --check ID` to `review k6` and `evaluate`: the evidence has to match the check, the request count and the SHA-256 of a small JSON manifest before any rule is applied. A mismatch exits 2. See [tie the evidence to its run](docs/policy-review.md#tie-the-evidence-to-its-run).
- Add opt-in `--attestation`, `--trusted-root` and `--producer` to `review k6` and `evaluate`: the GitHub CLI checks offline that a named workflow signed the manifest, before any rule is applied. Anything else exits 2, and a valid signature approves nothing. JSON has a new `provenance` field beside `check`. See [check who signed the manifest](docs/policy-review.md#check-who-signed-the-manifest).
- Check a signed manifest in `audit` too, with the same options as the review. A record has a new `provenance` field that says who signed. Add a signed sample and two example workflows: one [measures and signs](examples/github-signed-load-test.yml), the other [reviews a policy change](examples/github-signed-policy-review.yml) on that evidence. The first one skips its jobs on every branch but `main`, and records without `provenance` are still valid.
- Add `review history`: replay a base and a proposed k6 policy on up to 50 recorded runs of earlier releases, each tied to its manifest. The report says which runs are newly accepted, newly blocked, unchanged or invalid; an invalid run exits 2. It has a [JSON Schema](docs/policy-history-v1.schema.json) and an [example workflow](examples/github-policy-history.yml). See [replay a policy on earlier releases](docs/policy-review.md#replay-a-policy-on-earlier-releases).
- Add `review mutations`: remove and double each limit of a k6 policy, one at a time, and show which recorded runs of a history notice. An unnoticed one exits 1. The counts name what they are out of, and made-up cases are never counted. It has a [JSON Schema](docs/policy-mutations-v1.schema.json). See [find limits that your runs do not test](docs/policy-review.md#find-limits-that-your-runs-do-not-test).
- Add `review coverage`: compare a native policy with an inventory of expected endpoints and checks. What is missing, ambiguous or unsupported exits 1. It has a [JSON Schema](docs/policy-coverage-v1.schema.json) and an [example workflow](examples/github-policy-coverage.yml). See [compare a policy with an inventory](docs/policy-review.md#compare-a-policy-with-an-inventory).
- Add `audit`: repeat a saved `review` report on its files and record the digests, the findings, the decisions on recorded runs and invalid runs, apart from what was only supplied. A report that does not follow from the files exits 2. It never authorizes a deployment and has a [JSON Schema](docs/policy-audit-v1.schema.json). See [keep a record of a review](docs/policy-review.md#keep-a-record-of-a-review).
- Add `review environments`: compare the native policies of two to ten named environments. A check that is different, missing or incompatible exits 1 unless a list of intended differences holds its value. It has a [JSON Schema](docs/policy-environments-v1.schema.json). See [compare the policies of several environments](docs/policy-review.md#compare-the-policies-of-several-environments).
- Add `review guardrails`: hold a native policy to minimum requirements from a trusted file, whatever the policy was before. A violation exits 1, and what cannot be compared exits 2. It has a [JSON Schema](docs/policy-guardrails-v1.schema.json) and an [example workflow](examples/github-policy-guardrails.yml) that takes the guardrails from the default branch. See [hold a policy to trusted guardrails](docs/policy-review.md#hold-a-policy-to-trusted-guardrails).
- Add `--exceptions FILE` to `review guardrails`: a trusted list of violations that are permitted up to a value and until a time. A covered violation stays in the report, and the check exits 1 again from the second of the expiry on. See [exceptions for a limited time](docs/policy-review.md#exceptions-for-a-limited-time) and a [daily workflow](examples/github-guardrail-exceptions.yml) that notices it.
- Read saved k6 evidence in less memory: a run at the limits (10,000 samples, 30 MiB) took 33 MiB on top of the program and now takes 3, in about three quarters of the time. Decisions, limits and accepted files stay the same. `tools/benchmark_evidence.py` repeats the measurement.
- Review policies with several endpoints in `review gate`: endpoints are matched by route, each is reviewed by itself, and a removed one asks for review. JSON has an `endpoints` list for them; two policies with one endpoint each keep their output. See [policies with several endpoints](docs/policy-review.md#policies-with-several-endpoints).
- Add a [Kubernetes role](examples/README.md#give-the-check-its-own-role) for `examples/check_deployment.py`, limited to one deployment and its namespace. The Kubernetes job in CI now runs with it and checks what it denies.
- Add a [GitLab merge request job](examples/README.md#review-a-policy-change-in-a-gitlab-merge-request) that reviews a change of `gate.yml` offline against the commit of the target branch. A finding is a warning; an invalid policy fails the job.

## [1.1.0] - 2026-12-29

- Review two supported release policies offline and show reproducible cases that change the decision. Test individual restorations and separate generated examples from recorded k6 measurements.
- Apply global k6 thresholds to saved granular JSON with an expected request count, optional JSON output and JUnit. See [examples and limits](docs/policy-review.md).
- Include native p99 and error budgets, bounded concurrency and validation improvements from the 1.x development branch. Existing live checks keep their exit codes.

## [1.0.0] - 2026-12-28

- Generate a policy from prompts, explicit options or a local OpenAPI 3.x file. Check the policy offline with `--validate-config`.
- Verify response media types and header presence. Limit p95 increases when comparing live builds.
- Export versioned JSON summaries and compare saved measurements offline. Existing JSON consumers can keep using `--format json`.
- Run both passing and blocked checks in the Docker Compose example.

- Try a policy with `--report-only` or the Action's `enforce: 'false'`. A block warns and exits 0. Invalid settings and report errors still fail.
- Check JSON array lengths with `min-items` and `max-items` in the CLI, YAML and Action. Thanks to @Djekia for [#86](https://github.com/ppsudipta/HTTP-Release-Gate/pull/86).
- Set bounded GET concurrency, p99 limits and fractional error budgets in the CLI and Action.
- Configure expected status, keep-alive and readiness retries directly in the Action. Non-default readiness retry settings now require two-route mode.
- See failed request counts, observed array lengths and troubleshooting suggestions without recording response bodies.

## [0.7.1] - 2026-12-28

### Changed
- PyPI preview is hosted directly.

## [0.7.0] - 2026-12-28

### Added
- Response shape drift checks: `--save-shape`, `--check-shape` and `--ignore-field`, also available in the Action.
- HEAD probes.
- Markdown reports with `--format markdown`.
- Nested JSON keys, expected status codes, keep-alive and readiness retries.
- Suite HTML reports and names.
- Friendlier connection errors, a starter config, a troubleshooting guide and a FastAPI example.

## [0.6.0] - 2026-12-27

### Added
- Multi-endpoint YAML policies, typed JSON assertions and JUnit reports.
- Laravel API example.

### Fixed
- Required-key checks reject non-standard JSON constants.

## [0.5.1] - 2026-12-27

### Changed
- Updated the GitHub Actions examples and installation links.

## [0.5.0] - 2026-12-27

### Added
- One-route checks, HTTPS and JSON POST.
- Node.js example of a release blocked by latency.

## [0.4.1] - 2026-12-27

### Changed
- Action named and its inputs documented.
- Verified against a Kubernetes pod.

## [0.4.0] - 2026-12-27

### Added
- p95 latency gate.

## [0.3.0] - 2026-12-27

### Added
- Build comparisons, a portable download and a CI Action.

## [0.2.0] - 2026-12-27

### Added
- Local HTTP smoke test for CI.

## [0.1.0] - 2026-12-19

### Added
- First release: architecture, decision records and dependency checks.

[1.0.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v1.0.0
[0.7.1]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.7.1
[0.7.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.7.0
[0.6.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.6.0
[0.5.1]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.5.1
[0.5.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.5.0
[0.4.1]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.4.1
[0.4.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.4.0
[0.3.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.3.0
[0.2.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.2.0
[0.1.0]: https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v0.1.0
