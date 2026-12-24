# Budget 1.0.1 development comparisons · December 15, 2026

KI platform base 275ec691bbe35b45346f0e8e2322747c4e8ad977 with the deployed working tree. All four completed trials share the same harness, track, 65,536-token context, 16,384-token output cap and default thinking. GPT-6.3 Astra at medium effort reviewed synthetic work. Scores are provisional. Each row represents one completed trial.

| Criteria | Model and trial | First | Final | Repairs | Output tokens | Trial wall time |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| MC-11, MC-13 | Qwen3 Coder Next · 5ff8ffea49f44543a7ac27297280c028 | 81.67 | 100 | 1 | 4,956 | 94.82 s |
| MC-11, MC-13 | Qwen3.8 27B · 2c0bef1d22ba4514a29b33fb1341523e | 99 | 99 | 0 | 19,537 | 934.29 s |
| MC-11, MC-13 | DeepSeek V4 Flash 0731 · 941693528f5b4417ae6e98a226b2f0e7 | 99 | 99 | 0 | 3,966 | 177.11 s |
| MC-11, MC-13 | Previous Qwen4 35B A3B · 679810139d5f4fc9a48c0a52c38a0647 | 90.33 | 99.67 | 1 | 20,701 | 281.36 s |

MC-12. DeepSeek startup 0bd58420f82544558983f3aca49cdd28 was cancelled before inference. The oMLX balanced memory guard estimated 90.78 GB against 90.67 GB allowed. The successful retry used the built-in aggressive guard in the disposable benchmark settings only. Its 177.11 seconds exclude the cancelled startup and benefit from cached weight hashes. Production settings stayed unchanged. KI reported restoration for each trial, including the cancellation. Final status was ready with Qwen3 Coder Next at 96,000 tokens and an empty queue.

MC-14. Checked the authorized KI evaluations API for complete status, matching artifact fingerprints and harness, score, reviewer and elapsed time. All four completed runs passed. Coder Next corrected missing account and month filtering and refund assertions. DeepSeek and Qwen3.8 both earned 100 on the checks and 97 from Astra. Both lacked some edge-case tests. No qualification or holdout runs were requested.
