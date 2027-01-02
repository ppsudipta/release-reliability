# Two green reports, different checks

This synthetic example asks a different question from [duplicate names within a run](../junit-identity-check/README.md). If a passing check disappeared between runs, would the total tell us?

Use Python 3.12 and PyYAML from the [contribution guide](../../CONTRIBUTING.md). Run from the repository root.

```sh
python examples/junit-inventory/demo.py
```

The script runs the CLI against a temporary loopback shop. Each run gets fresh JSON and JUnit files. Native `reconcile` checks that the two files agree within that run. The script then compares the JUnit class and name pairs to the original cart and payment checks.

| Change from original | Passing cases | Removed | Added |
| --- | ---: | ---: | ---: |
| None | 2 | 0 | 0 |
| Replace pay with help, changing name and route | 2 | 1 | 1 |
| Change the route to help but keep the pay name | 2 | 0 | 0 |

A changed name deserves review. It might just be a rename. The final control shows why stable names alone cannot prove the intended routes or thresholds ran. Review the actual configuration too.

## Optional cross-check with CodeTrials

The default example needs no other repository. To check the same temporary XML files with a second implementation, review [the pinned source](https://github.com/AryanSaini26/CodeTrials/blob/5e0a3bbcbd7df29409695b9051532e56bbd1ecf6/src/codetrials/junit_review.py) and save that file locally, preserving LF line endings.

```sh
python examples/junit-inventory/demo.py --codetrials /path/to/junit_review.py
```

This verifies the exact file digest, appends a call to its CLI entry point in a temporary copy and runs it with isolated Python and no site packages. It never fetches or installs a checker. With `--counts-only --require-same-tests` the comparison exits 0, 1 and 0 respectively. The script succeeds if those expected outcomes hold. The native gate passes in every run. This exercise makes no deployment decision.
