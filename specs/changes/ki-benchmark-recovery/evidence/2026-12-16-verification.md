# Benchmark 2.1 verification

KI platform 275ec691bbe35b45346f0e8e2322747c4e8ad977 with pre-existing local work, harness 63177040377ad474. Resolved service/ki to platform/ki and captured the dirty baseline before staging. No source commit. Only benchmark modules, dashboard, tests and related spec documents changed. Verification used disposable fixtures before the four live runs.

| Criteria | Check in temporary checkout | Result |
| --- | --- | --- |
| KR-01, KR-02, KR-03 | `python3 -m unittest discover -s tests` | Exit 0. All 163 passed, including checkpoint selection, regression, tool feedback, blocked paths, recovery, disqualification, grading and reviewer failure. The initial run exposed a missing preset in a legacy test and a mutable mock input. The final run covered both fixes. |
| KR-04, KR-05 | `node --check ki/web/evaluations.js` and `node --test tests/evaluation_scores.cjs` | Exit 0. Three tests for selected versus latest, mixed sampling settings, grades and archives. |
| KR-01, KR-04 | `bash browser.sh` at 1280 and 390 pixels | Both WebKit sessions exited 0. Checked archive switching, unavailable settings, grading zero, automated score retention, qualification enforcement and width. |
| KR-05 | `python3 -B -c 'from ki.eval_metrics import sample;print(sample())'` | Exit 0. Sampled pressure, swap, GPU allocation and in-use GPU memory. Missing values remain absent. |
| KR-06 | `python3 live.py before`, `python3 ki_ctl.py install` in the owning checkout, then `python3 live.py run` | Exit 0. Fingerprinted 10 records, reloaded the local hub, checked the active harness and submitted four isolated development jobs. |

## Reading the results

The Budget fixture and reviewer weighting are unchanged. Format is a separate gate. Only the strongest candidate in a given tier advances. KI keeps the last attempt for comparison and separately identifies retained code. A disqualification determines the official zero even if an earlier artifact remains. A reported output limit applies to an individual turn. Repetition flags use repeated eight-word phrases and a low ratio of distinct words in returned content. Hidden reasoning is excluded from this diagnostic.

Memory figures are samples, not allocation limits. System GPU counters come from the Apple GPU driver's PerformanceStatistics. Pressure and swap use macOS sysctl. The baseline precedes the temporary unloading of the prior inference model. The runtime process RSS is separate. Peaks can include other apps. No single counter establishes how much memory a model needs or whether memory caused a failure.

## Post-run checks

| Criteria | Command in the verification directory | Result |
| --- | --- | --- |
| KR-01, KR-04 | Read-only evaluations API response piped to `node dashboard.cjs`. Compared served JavaScript to the tested file with `cmp`. | Exit 0. Verified 12 completed scorecards, selected scores and existing operator grades. Untested penalty cells remained empty. |
| KR-02, KR-05, KR-06 | `python3 build_report.py` | Exit 0. All four reviews and results reconciled with automatic scoring, earlier records unchanged, queue empty and Qwen3 Coder Next restored at 96,000 tokens. [Runs and observations](2026-12-16-results.md). |
