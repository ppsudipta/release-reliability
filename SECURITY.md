# Security policy

## Report privately

[Report a vulnerability to the maintainers](https://github.com/ppsudipta/HTTP-Release-Gate/security/advisories/new). Please keep sensitive details out of public issues and pull requests.

Include the affected version or commit, installation method, expected and observed behavior, impact and a minimal reproduction using a local fixture. Remove tokens, private URLs, real payloads and identifying logs. If a credential was exposed, revoke it immediately at the issuer.

Fixes target the latest release line. Include the exact tag when reporting an older package or container. Maintainers will assess impact privately and coordinate a fix and disclosure with the reporter.

## Running checks safely

- Treat the service under test, its configuration and its build scripts as code you need to trust. Loopback does not make an unreviewed application safe to receive secrets.
- Run fork tests on disposable runners without production credentials. Review every new commit before approving its workflow, especially changes to workflows, composite actions, build scripts and dependencies.
- Use synthetic data and short-lived test credentials. Review field names in shape files and labels in reports before sharing artifacts.
- For sensitive pipelines, pin the Action to a reviewed full commit SHA. Verify distribution checksums against the release you selected.

## Policy and evidence trust

- Use a separately pinned trusted CLI revision, trusted base policy and proposed policy files treated as data. Do not grant release secrets to contributor workflows.
- Keep raw k6 artifacts private; tags and URLs can contain identifying or sensitive information. A manifest checksum detects mismatched bytes, not authenticity. Obtain check identity and evidence from a trusted CI run, not from a pull request.
- Take the files for `review guardrails`, the one with exceptions included, and the workflow that runs it from the default branch, never from the pull request under review. See [where the guardrails come from](docs/policy-review.md#where-the-guardrails-come-from).
- The [record of reviewer decisions](docs/policy-review.md#keep-a-record-of-the-decisions) is a workflow artifact: people with write access can delete it, and it authorizes nothing. The optional [required check](docs/policy-review.md#require-the-decisions-before-a-merge) can be forged by people with write access unless a GitHub App of your own sets it.
- For [signed k6 evidence](docs/policy-review.md#check-who-signed-the-manifest), supply a trusted root and expected producer independently of the evidence. Version 1.2.0 uses the GitHub CLI for offline attestation verification in `review k6`, `evaluate` and `audit`. A valid signature identifies the producer under those trust settings. It does not verify reviewer identity or authorize a deployment.
- The [list of reviewers](docs/policy-review.md#let-teams-decide) and its team rules count only as they are on the default branch of the repository under review. Protect each copy with CODEOWNERS: whoever can change it can change who decides there.
- A review result, including no relaxation found, never approves deployment. Report suspected vulnerabilities privately rather than posting sensitive evidence in the community examples issue.

## Release review

Check the source revision, tests and artifact checksums before publication. Keep publishing credentials in their designated environments. Protect changes to those workflows and rotate credentials at the issuer if compromise is suspected.
