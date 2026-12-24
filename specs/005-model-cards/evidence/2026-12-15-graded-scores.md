# Graded trial visibility

KI checkout 275ec691bbe35b45346f0e8e2322747c4e8ad977 with local edits. Presentation changes only. No production grades, stored scores, benchmark definitions or harness IDs were changed.

| Criteria | Check | Result |
| --- | --- | --- |
| MC-16 | `node --test tests/evaluation_scores.cjs` | Exit 0. Original final attempt scores, combined scores, zero grades, mixed cohorts, cancellations, version filtering and unavailable configurations. |
| MC-16 | `bash browser.sh` in isolated WebKit fixture | Exit 0 at 390 and 1280 px. Graded a synthetic 88 with zero, checked 79.2 combined, checked N/A for an ungraded combination and reopened Automated to verify 88. |
| MC-16 | `python3 compare.py | node compare.cjs` in temporary verification directory | Exit 0. Read-only evaluation summaries and attempt scores reproduced the four recorded Budget 1.0.1 automated results and current weighted scores. |
| MC-16 | `node --check ki/web/app.js && node --check ki/web/evaluations.js` | Exit 0. |
| MC-16 | `python3 scripts/check_specs.py --strict specs/005-model-cards` | Exit 0. |
