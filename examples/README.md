# CI and Kubernetes examples

Start with the [offline checkout example](../docs/policy-review.md) for k6 replay and native YAML policy review.

The [live GitHub Actions workflow](github-actions.yml) starts a local API and checks it. For a slow HTTP 200 response, try the [Node.js example](node/README.md).

### Policy review on GitHub Actions

Choose the v1.2.0 example for the question you want to answer. Review permissions, trusted inputs and repository rules before copying a workflow.

| Question | Example |
| --- | --- |
| Which policy changes need review? | [Markdown summary](github-policy-review.yml), [k6 history](github-policy-history.yml) and [expected checks](github-policy-coverage.yml) |
| Who reviewed each weakened rule? | [Per-finding decisions](github-policy-approvals.yml), [decision history](../docs/policy-review.md#keep-a-record-of-the-decisions) and [optional required status](github-policy-required.yml) |
| Are minimum requirements still enforced? | [Guardrails](github-policy-guardrails.yml) and [daily exception check](github-guardrail-exceptions.yml) |
| Which workflow produced the measurements? | [Measure and sign](github-signed-load-test.yml), then [verify and review](github-signed-policy-review.yml) using [trusted inputs](../docs/policy-review.md#two-workflows-for-it). |

### Live checks on other platforms

For GitLab and Jenkins, download the [standalone Python app](https://github.com/ppsudipta/HTTP-Release-Gate/releases/tag/v1.2.0) and verify it against SHA256SUMS. Place it at the workspace root. Start your candidate **in the same runner network namespace** and wait for startup before invoking the gate. Adapt the port, safe GET routes and limits to your service. Both examples block promotion on a failed check and retain the HTML and JSON reports.

- **GitLab** — Merge the [job](gitlab-ci.yml) into a pipeline with a test stage. Supply a project-specific `before_script` that starts your service. A separate service container usually cannot be reached on loopback. The result is also in the **Tests** tab of the pipeline and in the merge request, by the [JUnit report](https://docs.gitlab.com/ci/testing/unit_test_reports/) of the job. The exit code decides whether the job fails, not that report.
- **Jenkins** — Add the [stage](Jenkinsfile) after startup on the same Unix agent with Python 3.10+. It needs the plugins [Pipeline](https://plugins.jenkins.io/workflow-aggregator/) and [JUnit](https://plugins.jenkins.io/junit/), which adds the result to the **Test Result** of the build. The exit code decides whether the build fails: a blocked check stays a failure, never only unstable.
- **Docker** — See the [container instructions](../docs/usage.md#docker).

## Review a policy change in a GitLab merge request

[This job](gitlab-policy-review.yml) compares `gate.yml` of a merge request with the one of its target branch. It is separate from the live check above: it starts nothing, sends no request and approves no deployment. Merge it into a pipeline with a test stage. See [the supported native policy checks in 1.2.0](https://github.com/ppsudipta/HTTP-Release-Gate/blob/v1.2.0/docs/policy-review.md).

| Exit code | Meaning | In GitLab |
| --- | --- | --- |
| 0 | No relaxation found by a bounded search | Passed |
| 1 | A case that only the new policy accepts | Passed with a warning, or failed without `allow_failure` |
| 2 or another | No review: an invalid or unsupported policy, no `gate.yml` in one of the commits, or a failed setup | Failed |

The result is the artifact `policy-review.json`, also after a finding. It holds limits and made-up measurements, never a route, a header or a k6 record. After exit 2 it is empty.

**What it trusts.** The job installs a fixed release and reads both policies out of Git as data. The base is the commit of the target branch that the merge request starts from, or the target branch itself in a merged results pipeline. Nothing of the merge request is executed, and the job needs no secret and no token. But GitLab takes `.gitlab-ci.yml` from the source branch, so a merge request can also change or remove the job. Require an approval for that file with [Code Owners](https://docs.gitlab.com/user/project/codeowners/), or enforce the job from outside the project with a [pipeline execution policy](https://docs.gitlab.com/user/application_security/policies/pipeline_execution_policies/). Those need a paid tier.

Try the command of the job from the root of this repository. The first change is a finding (exit 1), the same change the other way round is stricter (exit 0), and no change at all exits 0 too:

```sh
d=examples/policy-review
http-release-gate review gate "$d/base.yml" "$d/change.yml" --json
http-release-gate review gate "$d/change.yml" "$d/base.yml" --json
http-release-gate review gate "$d/base.yml" "$d/base.yml" --json
```

A test runs the script of the job in a temporary Git repository. It does not replace a pipeline of your own project: this repository has no GitLab CI.

## Share an example from your CI workflow

Tried HTTP Release Gate? Contribute a [sanitized screenshot or reproducible CI result](https://github.com/ppsudipta/HTTP-Release-Gate/issues/166). State the version, observed and expected decision, and whether this is a local fixture or an authorized project. Only share material you have permission to publish; exclude credentials, private URLs and raw production evidence. Proposed governance integrations are listed in the [roadmap](../ROADMAP.md#planned-feature-backlog), not in the live examples.

## Check a Kubernetes deployment

Use an existing disposable test namespace and explicit context. The wrapper needs kubectl and [three permissions](#give-the-check-its-own-role). It never applies a manifest or changes a deployment.

```sh
python3 examples/check_deployment.py --context kind-demo --namespace demo \
  --deployment shop --container-port 8080 --ready /health --work /api/products \
  --require-key products --max-p95-ms 350
```

The script waits for rollout status, opens an ephemeral loopback port to one selected pod, runs the check and closes the tunnel. Diagnostics go to stderr and the check report goes to stdout. Exit 2 also covers setup or timeout failures. Set a job timeout of at least three minutes.

A passing result covers one pod. It does not test the Ingress, load balancer, TLS termination, traffic distribution or every replica. For a busy deployment, coordinate rollouts so a second revision cannot replace the candidate between checks. Use only safe GET routes.

### Give the check its own role

[This manifest](kubernetes/check-role.yaml) has a ServiceAccount, a Role and a RoleBinding for the deployment `shop` in the namespace `demo`. Change both names to yours.

| Resource | Verbs | Used for |
| --- | --- | --- |
| `deployments`, only `shop` | `get`, `list`, `watch` | `kubectl rollout status` reads the deployment and follows it until the rollout is done. |
| `pods` | `get`, `list` | `kubectl port-forward` finds a pod of the deployment and checks that it runs. |
| `pods/portforward` | `create` | It opens the tunnel to that pod. |

An administrator applies it once and creates a short-lived token. The job signs in with that token alone:

```sh
kubectl apply -f examples/kubernetes/check-role.yaml
token="$(kubectl --namespace demo create token http-release-gate --duration=30m)"

kubectl config set-credentials http-release-gate --token="$token"
kubectl config set-context http-release-gate --cluster=kind-demo --user=http-release-gate
python3 examples/check_deployment.py --context http-release-gate --namespace demo \
  --deployment shop --container-port 8080 --ready /health --work /api/products
```

Nothing else is allowed: no Secrets, logs, `exec`, other namespaces or changes. RBAC cannot limit `pods/portforward` to the pods of one deployment, so the role can open a tunnel to every pod in its namespace, with any port. Use a namespace that holds only the service under test. The token is a credential: keep it out of logs and reports.

Run `python3 -m unittest discover -s tests -v` from the root to exercise the wrapper with a simulated kubectl command and real local HTTP requests.

## Verify the Kubernetes integration

Open an [HTTP Release Gate workflow run](https://github.com/ppsudipta/HTTP-Release-Gate/actions/workflows/release-reliability-tests.yml) on main. The `kubernetes-gate` job runs the wrapper against a [one-pod deployment](../tests/kind/deployment.yaml) in an ephemeral kind cluster. The product API binds only to loopback in that pod. Each route has the same 250 ms p95 ceiling and requires the `products` JSON key. The job signs in with [the role above](#give-the-check-its-own-role) and checks that other operations are denied.

| Request path | Expected valid responses | Expected decision |
| --- | --- | --- |
| `/work` | 20/20 | Pass |
| `/slow` | 20/20 | Block on latency |
| `/login` | 0/20 | Block on invalid JSON |

The [test harness](../tests/kind/verify.py) checks readiness, response counts, the reason for a block and the process exit code. The GitHub job summary shows measured p95 values. Its `kubernetes-gate` artifact holds the individual reports. The workflow creates its own fixture and cluster. You only need the wrapper to check an existing deployment.
