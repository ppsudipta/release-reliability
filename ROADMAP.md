# HTTP Release Gate — Road to v2.0

Our goal is lightweight, explainable release policy intelligence: help reviewers catch changes that silently weaken release checks, keep the measurements fixed, show when a decision changes and verify a proposed correction. Keep live checks small enough to run in CI. The CI/CD platform retains deployment and rollback authority.

## What to try in 1.2

Start with the [checkout walkthrough](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md). Replay the same evidence after removing the p99 limit, then restore the rule. Use [review history](docs/policy-review.md#replay-a-policy-on-earlier-releases) to see which past runs would change decision.

- Review several endpoints, response assertions and k6 groups. Export a versioned JSON report or a Markdown summary. Keep recorded results separate from synthetic cases.
- Generate a starter policy from Postman, wait for suite readiness and inspect request phases. A single GET check can exclude warm-up requests from measured samples.
- [Verify a signed manifest](docs/policy-review.md#check-who-signed-the-manifest), reconcile suite reports and inspect the Docker image inventory. See the [changelog](CHANGELOG.md#120---2027-01-02) for the full release.

### Features available in v1.2.0

The CLI runs locally. The [review workflows](docs/policy-review.md#decide-on-single-findings-in-a-pull-request) are examples to configure in your repository. A workflow record is subject to artifact retention and access permissions. No command grants deployment approval.

| Issue | Feature | Scope | Interface |
| --- | --- | --- | --- |
| [#157](https://github.com/ppsudipta/HTTP-Release-Gate/issues/157) | Historical release replay | Identify earlier recorded results that would change decision under a proposed policy. | CLI |
| [#158](https://github.com/ppsudipta/HTTP-Release-Gate/issues/158) | Trusted policy guardrails | Detect violations of independently supplied mandatory requirements. | CLI |
| [#159](https://github.com/ppsudipta/HTTP-Release-Gate/issues/159) | Bounded policy mutation testing | Reveal which changes affect supplied evidence without claiming exhaustive proof. | CLI |
| [#160](https://github.com/ppsudipta/HTTP-Release-Gate/issues/160) | Cross-environment comparison | Surface missing, different or incomparable protections across profiles. | CLI |
| [#161](https://github.com/ppsudipta/HTTP-Release-Gate/issues/161) | Time-limited exceptions | Track narrowly scoped reviewed deviations with explicit expiry. | CLI |
| [#162](https://github.com/ppsudipta/HTTP-Release-Gate/issues/162) | Audit records | Preserve versioned policy/evidence identities, distinct decisions and limitations. | CLI |
| [#163](https://github.com/ppsudipta/HTTP-Release-Gate/issues/163) | Signed evidence verification | Optionally authenticate provenance using established verification tooling. | CLI |
| [#164](https://github.com/ppsudipta/HTTP-Release-Gate/issues/164) | Structural policy coverage | Compare configured checks with an expected inventory, distinct from measured coverage. | CLI |
| [#165](https://github.com/ppsudipta/HTTP-Release-Gate/issues/165) | Advanced JSON assertion review | Reproduce changes to supported type and array-length requirements with the real classifier. | CLI |
| [#172](https://github.com/ppsudipta/HTTP-Release-Gate/issues/172) | Per-finding PR decisions | Approve or reject individual policy findings using authenticated, revision-bound reviewer decisions. | Optional GitHub workflow |
| [#173](https://github.com/ppsudipta/HTTP-Release-Gate/issues/173) | Reviewer audit trail | Keep reviewer events in a workflow artifact. Writers can delete the artifact. | Optional GitHub workflow |
| [#174](https://github.com/ppsudipta/HTTP-Release-Gate/issues/174) | Required breaking-change gate | Configure a ruleset to require the policy status before merging. | Optional GitHub workflow |
| [#175](https://github.com/ppsudipta/HTTP-Release-Gate/issues/175) | Multi-repository team review | Configure team quorum rules per repository in a trusted reviewer list. | Optional GitHub workflow |

## Next priorities

- Verify reviewer identity and bind each decision to the revision and evidence under review. Preserve a verifiable history across revocations and retention changes.
- Define report compatibility requirements and test the offline dashboard against versioned fixtures.
- Measure startup, validation, policy review and report generation in a documented environment. Use the [offline benchmark](docs/performance.md) to establish a baseline before enforcing a budget.
- Validate installation and upgrades, portable builds, trust settings and supported CI environments. Document intentional compatibility changes and provide migration steps.

Each addition needs a reproducible decision change, an unchanged or stricter control, invalid-input tests and a documented limit. Invite contributors to share [sanitized, reproducible examples and screenshots](https://github.com/ppsudipta/HTTP-Release-Gate/issues/166). Publish only with permission and label demonstrations separately from production usage.

We defer fixed-rate scheduling, ramp stages and weighted traffic generation (#52, #53 and #58). Use k6 for those workloads and bring the resulting evidence into the review.

## Road to v2.0: future milestones

The targets below can change as tests and user feedback guide the work.

| Milestone | Focus | Target outcome |
| --- | --- | --- |
| v1.1 (released) | Policy review foundation | Reproduce decision changes on saved k6 runs and test individual rule restorations. |
| v1.2 (released) | Policy review and CI | Review multiple endpoints, historical evidence and guardrails. Offer optional reviewer workflows. |
| v1.3 | CI/CD adoption and historical replay | Expand compatibility tests across runners, report versions and trusted historical inputs. |
| v1.4 | Policy intelligence and performance | Calibrate benchmarks, validate larger histories and refine coverage reporting. |
| v1.5+ | Governance, interoperability and release reliability | Strengthen reviewer identity, audit durability, release provenance and migration guarantees. |
| v2.0 | Production-grade release policy intelligence (goal) | Demonstrate correctness, performance and compatibility across supported workflows. |

## Planned feature backlog

The [governance and dashboard workstreams](#governance-and-optional-dashboard-workstreams) extend the v1.2.0 workflows. See [verified decisions](https://github.com/ppsudipta/HTTP-Release-Gate/issues/293) and the [offline dashboard](https://github.com/ppsudipta/HTTP-Release-Gate/issues/274) for dependencies and proposed acceptance criteria.

### v2.0 — Release objectives

- **Differentiation:** review supported policy changes against fixed evidence, reproduce newly accepted cases, distinguish real measurements from synthetic examples, and verify proposed rule restorations. Do not claim exhaustive equivalence or automated deployment approval.
- **Speed:** publish reproducible benchmark results and calibrated performance regression budgets for representative workloads.
- **Reliability:** pass required regression, cross-platform, integration and release-verification checks. Demonstrate pass, block, review-findings and invalid-input behavior with documented examples.
- **Security:** verify release artifacts and supply-chain controls, enforce resource bounds and privacy, and resolve release-blocking security findings, including unresolved high-severity alerts in scope.
- **Usability:** ship stable CLI, policy and report contracts, clear CI integrations, troubleshooting and migration documentation.
- **Scope:** complement k6 and other test tools rather than rebuilding their traffic-generation engines. Keep deployment and rollback under the CI/CD platform's control.

Review the evidence for these objectives before declaring the v2.0 milestone complete. The [issue tracker](https://github.com/ppsudipta/HTTP-Release-Gate/issues) remains the source of truth for individual tasks, designs and implementation status.

## Governance and optional dashboard workstreams

These are proposed engineering objectives, not shipped features or fixed release commitments. The core CLI remains lightweight and usable without a server.

| Workstream | Dependencies and acceptance |
| --- | --- |
| Verified decisions ([#293](https://github.com/ppsudipta/HTTP-Release-Gate/issues/293)) | #294–#299: authenticated reviewer identity, exact revision/evidence binding, revocation, durable tamper-evident history, independent verification and bypass resistance. Extend #172–#175 rather than replacing existing workflows. |
| Offline dashboard ([#274](https://github.com/ppsudipta/HTTP-Release-Gate/issues/274)) | #275–#282 and #292: consume existing versioned reports, show policy impact, latency, provenance and audit limitations; render safely without network access. |
| Optional persistent dashboard | #283–#288: threat model before implementation, bounded ingestion, storage, read-only API, retention, approval views and local-first packaging. |
| Organizational adoption | #300–#306: policy inheritance, least privilege, identity integration design, GitHub/k6 onboarding, recovery and end-to-end governance tests. |
| Multi-repository integrations | #289–#291 and #307–#308: access isolation, scoped CI ingestion, redacted notifications, inventory drift and opt-in diagnostics. |

### Delivery order and validation

1. Establish report compatibility and verified decision contracts; coordinate #275, #294 and #295.
2. Build offline views and durable audit verification in parallel once contracts are agreed.
3. Demonstrate a weakened rule, changed decision, authorized review, stale approval rejection and independent audit verification using synthetic evidence.
4. Review the hosted threat model before adding persistent services or organization identity integrations. Keep existing self-hosted governance commitments and CLI behavior intact.
5. Validate installation, upgrades, recovery, cross-repository isolation, privacy and performance before declaring the corresponding capabilities ready.

Signatures prove provenance within documented trust assumptions, not deployment authorization. Missing or unverifiable approval evidence must fail closed when enforcement is explicitly enabled. Contributors should coordinate through the two epics before implementation.

## Engineering principles

- **Performance first:** keep startup, policy validation, request dispatch and report generation efficient. Measure improvements rather than relying on speed claims.
- **Predictable decisions:** preserve pass, block and invalid-configuration semantics. Make every decision explainable, with reproducible measurements and explicit limits.
- **Security by design:** keep credentials and sensitive response data out of reports, validate inputs, bound resource use and preserve verified TLS. Respect the local-service and read-only safety boundaries of the existing design.
- **Developer experience:** make the first check simple and advanced policies approachable. Keep the core lightweight and integrations optional.
- **Compatibility:** protect established CLI, Action, policy and reporting contracts; document intentional changes and migration paths.
- **Community:** welcome focused tests, documentation, integrations, performance investigations and new ideas. Give contributors credit and discuss substantial changes before implementation.

## Development priorities

These engineering priorities support the path from v1.x to v2.0. Their order can change as contributors share results.

### Reliable foundations

- Strengthen automated regression tests, cross-platform checks and maintainability.
- Improve policy validation and editor support, including clear configuration errors.
- Strengthen versioned report compatibility and prevent accidental comparison of unrelated checks.
- Advance dependency hygiene, reproducible builds, release provenance and verifiable software inventories.

Related issues: [#70](https://github.com/ppsudipta/HTTP-Release-Gate/issues/70), [#81](https://github.com/ppsudipta/HTTP-Release-Gate/issues/81), [#96](https://github.com/ppsudipta/HTTP-Release-Gate/issues/96), [#102](https://github.com/ppsudipta/HTTP-Release-Gate/issues/102).

### Fast and efficient validation

- Establish reproducible benchmarks for startup, offline validation, controlled request execution, resource use and report generation.
- Optimize verified bottlenecks while preserving exact request budgets, safe concurrency, timeout behavior and deterministic reporting.
- Measure the effect of suite readiness, per-endpoint budgets, warm-up and phase timings on real CI runs.
- Track performance regressions and publish benchmark methodology alongside recorded results.

Related issues: [#46](https://github.com/ppsudipta/HTTP-Release-Gate/issues/46), [#55](https://github.com/ppsudipta/HTTP-Release-Gate/issues/55), [#57](https://github.com/ppsudipta/HTTP-Release-Gate/issues/57), [#99](https://github.com/ppsudipta/HTTP-Release-Gate/issues/99), [#100](https://github.com/ppsudipta/HTTP-Release-Gate/issues/100). See the [performance engineering approach](docs/performance.md).

### Integrations and developer workflows

- Improve policy setup, safe local imports, CI reporting and examples.
- Expand practical GitHub Actions, GitLab CI, Jenkins, Docker and Kubernetes workflows while keeping permissions minimal.
- Make existing release evidence easier to consume through standard machine-readable reports and observability integrations.
- Extend offline evaluation only when supported semantics can be checked against the source tool.

Related issues: [#32](https://github.com/ppsudipta/HTTP-Release-Gate/issues/32), [#33](https://github.com/ppsudipta/HTTP-Release-Gate/issues/33), [#41](https://github.com/ppsudipta/HTTP-Release-Gate/issues/41), [#47](https://github.com/ppsudipta/HTTP-Release-Gate/issues/47), [#60](https://github.com/ppsudipta/HTTP-Release-Gate/issues/60), [#104](https://github.com/ppsudipta/HTTP-Release-Gate/issues/104).

### Continuous release criteria for v1.x and v2.0

- Required regression, integration and release verification checks pass for the supported environments.
- Security review and dependency checks find no unresolved critical issues in the release scope.
- Release artifacts are reproducible where supported, with integrity verification and documented installation/upgrade paths.
- Performance benchmarks are reproducible, with measured overhead and documented resource limits.
- Compatibility and any intentional breaking changes are clearly documented.
- Representative CI/CD scenarios demonstrate reliable pass, block and invalid-configuration behavior.
- Documentation, examples and troubleshooting guidance match the shipped interfaces.

HTTP Release Gate focuses on the release decision; the CI/CD platform remains responsible for deployment and rollback. Dedicated performance and load-testing tools remain complementary.

## Help shape the roadmap

Start with [good first issues](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22) or [help wanted issues](https://github.com/ppsudipta/HTTP-Release-Gate/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22). Comment before beginning a task so contributors can coordinate. For a larger feature, open a discussion in an issue with the use case, proposed behavior and one design trade-off.

A focused regression test, a reproducible benchmark, a [permissioned screenshot](https://github.com/ppsudipta/HTTP-Release-Gate/issues/166) or a verified integration example can be just as valuable as a new feature. See [CONTRIBUTING.md](CONTRIBUTING.md) for the contribution workflow. Current functionality is documented in the [CLI and YAML reference](docs/usage.md).
