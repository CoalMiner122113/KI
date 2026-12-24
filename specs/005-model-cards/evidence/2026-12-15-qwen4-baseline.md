# Qwen4 development baseline · December 15, 2026

KI platform 275ec691bbe35b45346f0e8e2322747c4e8ad977 plus working tree edits. Deployed with python3 ki_ctl.py install. Qwen4 35B A3B Q4_K_M, llama.cpp b13056, 65,536 context, 16,384 output and default thinking. One Budget 1.0.1 development trial, automated review only.

| Criteria | Check | Observed result |
| --- | --- | --- |
| MC-15 | Reproduce the Budget 1.0.0 candidate tests as separate Python files in the sandbox | Exit 0. The earlier runner incorrectly rejected a valid import and informational output. Cancelled trial 60c6e3f6f54e473e9ea61736c18b3883 after the first unnecessary repair reached the output cap. Its evidence remains separate. |
| MC-13, MC-15 | python3 -m unittest discover -s tests in staging | Exit 0. 149 tests, including script imports, printed output and skipped or failing assertions. |
| MC-11, MC-13 | KI trial 679810139d5f4fc9a48c0a52c38a0647 | Passed after one repair. First pass 90 checks, 91 Astra, 90.33 combined. Failed candidate tests. Independently reproduced the refund assertion error and recursion. Revised submission 100 checks, 99 Astra, 99.67 combined. Missing explicit negative balance assertion in submitted tests. |
| MC-12 | Inspect live status following cancellation and completion | Restored managed Qwen3 Coder Next at 96,000 tokens on both occasions. Corrected run took 281.36 seconds. Sampled server peak RSS 25,400 MiB. |
| MC-14 | WebKit against installed KI | Exit 0. Qwen4 card showed 99.7, one provisional trial and N/A for 128K. |
| MC-15 | python3 scripts/check_specs.py --strict specs/005-model-cards | Exit 0. No errors or warnings. |

The development fixture tests a synthetic Budget module. No production service or financial data was used for the task. No qualification, holdout, repeatability or optimal configuration claim is made.
