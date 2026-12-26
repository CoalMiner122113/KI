# Cloud 03 platform checks

Run from the KI root with Git and CPython 3.12 on Linux. Use a private system temporary directory outside the checkout. The first command compares against the reviewed Cloud 02 manifest. For each subsequent increment pass the last successful report in the same handoff.

```sh
python3 -B scripts/check_platform_tests.py
python3 -B scripts/check_platform_tests.py --previous /path/to/previous/report.json
```

The command prints the private directory first. Each child runs discovery with a new temporary HOME. Keep the directory private. The verbose logs may contain tracebacks and fixture data. The structured report lists source revision and dirty status, manifest and previous report digests, outcomes by ID, additions, recoveries, exclusions, problems and both process exits. Preserve the report between increments. Starting over without `--previous` loses knowledge of later additions and recoveries. No invocation updates the manifest.

| Command exit | Interpretation |
| --- | --- |
| 0 | Portable checks passed. Inspect the full exit and exclusions separately. |
| 1 | Review required. At least one ID regressed, disappeared, skipped, failed for an unconfirmed cause or failed on rerun. |
| 2 | Incomplete check. Inspect the stage logs for a malformed report, interrupted worker, inconsistent totals, discovery drift or infrastructure error. |

## Before the run

Check the operator's instructions, allowed paths and [approved scope](spec.md). Verify the repository, source owner, published base, clean initial branch and input digests. Compare pending work with that base on later iterations. Approval is a handoff decision. A report cannot authorize an edit or a push.

## Evidence rules

1. Preserve ordinary unfiltered discovery on both platforms. Record test IDs before setup, because a Creator fixture shadows its ID method. Reconcile starts, completions, outcomes, counts and worker exit. Unexpected subtest or fixture failures cannot produce a complete passing result.
2. Compare with the pinned [183-case manifest](../../../tests/fixtures/cloud02-linux.json) and the preceding successful report when supplied. Any new case must pass. A recovered case stays in the portable set and a later relapse requires review.
3. For Linux exclusions, require the matching ID and outcome and [reviewed cause](../../../tests/fixtures/cloud02-causes.json). Eight direct errors and two chained errors require a missing executable from the subprocess launch. For the twelve cases where the application handles that exception, a read-only CPython trace observes the exact missing launch within the test or its workers. Also require the reviewed test statement, exception type, summary and application diagnostic. The trace never replaces a command or its result. Changed assertions, interpreter differences or missing evidence can require manual review. Do not relax an exclusion to clear a failing run.
4. A second process rediscovers the inventory and reruns the full set minus only confirmed exclusions. Account for each ID in exactly one partition. An unexplained failure remains eligible for rerun and still blocks success if it passes on retry.
5. Return a review diff and exact commit on cloud. The [Mac checklist](evidence/mac-checklist.md) covers native acceptance, publication to main and the next cloud synchronization. Source publication does not install or restart KI.
