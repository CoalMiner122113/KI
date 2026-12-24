# Benchmark 2.0 verification

Base 275ec691bbe35b45346f0e8e2322747c4e8ad977 with pre-existing local work. Harness dfc932f4dfeb2889. The initial checkout had local changes across other platform, companion and documentation files. Only the reviewed benchmark files, tests and specifications were copied from staging. No commit. All data in the exercise is synthetic.

| Criteria | Check | Result |
| --- | --- | --- |
| KB-01, KB-02, KB-03, KB-04, KB-05, KB-06 | `python3 -m unittest discover -s tests` in a temporary copy | Exit 0, 155 tests. The first run caught false credit for an uncalled single-line assertion. The final run instruments evaluated assertions in the sandbox. Includes sandbox denials, oracle, seeded defects, missing review, grade 0, stopping rules and track isolation. |
| KB-01, KB-06 | `node --check ki/web/evaluations.js` and `node --test tests/evaluation_scores.cjs` | Exit 0. Two tests covering grade visibility, versions, harnesses, pass rates and missing settings. |
| KB-01, KB-06 | `bash browser.sh` with isolated WebKit fixture at 1280 and 390 pixels | Both exited 0. Switched archives and returned, forced qualification repeats, saved grade 0, verified combined and automated after reopening. |
| KB-05 | `ki.eval_review.review` on an empty synthetic submission | Exit 0. Astra medium scored zero. |
| KB-07 | `python3 ki_ctl.py install`, then `python3 live.py run` with the operator API in a temporary directory | Ready at 18765. Four jobs accepted. Compared canonical SHA-256 hashes of all six previous trial records through the read-only API before and after installation. |

## Scope

The benchmark uses a simulated client matching question topics, a read-only file selection tool and a synthetic Python module. It does not assess a native UI or unrestricted editing of a production checkout. Development, qualification and holdout use different inputs. Qualification and holdout were excluded from the matched rerun. Tests and the dashboard normalize the 60 deterministic and 30 review points separately for presentation. An operator grade contributes ten points at most.

| Criteria | Post-run command in the verification directory | Result |
| --- | --- | --- |
| KB-01, KB-06 | `python3 -c "from check import *;print(json.dumps(api('evaluations')))"` piped into `node view.cjs` | Exit 0. Verified live reports with deployed JavaScript, including original human-weighted results, eight automated scores, four new ungraded cells, and version separation. |
| KB-04, KB-05, KB-07 | `python3 report.py` using read-only evaluation API data | Exit 0. Verified scores, trial identity, matched settings, actual reviews, previous records and runtime restoration. [Results](2026-12-16-results.md). |
| KB-04, KB-07 | `python3 diagnostic.py` | Exit 0. Unscored sandbox diagnostic on Qwen3.8 after removing Markdown fences. Passed 11/19 cases. |
