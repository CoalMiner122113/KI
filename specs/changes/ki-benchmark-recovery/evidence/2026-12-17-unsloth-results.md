# KI Benchmark 2.1 on Unsloth, December 17, 2026

KI platform base `275ec691bbe35b45346f0e8e2322747c4e8ad977` plus working tree. Harness `542911f3fa00dfbf`. One development trial per model with 65,536 total context, 16,384 output per turn, default effort, temperature 1.0, top P 0.95 and default repetition penalty. GPT-6.3 Astra medium reviewed the synthetic submissions. Scores exclude operator grades. A pass requires at least 90 and every mandatory check.

The [previous development trials](2026-12-16-results.md) used harness `63177040377ad474`. The runtime integration changed the harness fingerprint. The project, cases, scoring and reviewer code were unchanged. See the [Unsloth installation measurements](../../ki-unsloth/evidence/2026-12-17-mac.md). The runtime and weight files changed together. Single trials cannot establish repeatability or isolate the effect of quantization.

| Criteria | Model | Attempt scores in order | Selected | Automated | Pass | Tool calls by turn | Output tokens | Seconds |
| --- | --- | --- | ---: | ---: | --- | --- | ---: | ---: |
| KR-01, KR-02, KR-06 | Qwen4 UD-Q4_K_M | 22.22 → 35.56 → 62.0 → 34.44 → 62.0 | 3 | 62.0 | No | accepted | 67,396 | 752.5 |
| KR-01, KR-02, KR-06 | DeepSeek V4 Flash UD-IQ3_XXS | 51.44 → 54.22 → 54.22 → 54.22 | 2 | 54.22 | No | accepted | 19,575 | 750.8 |

## Verification and resource use

The case count includes all hidden legacy, extended and change cases. A missing defect count indicates the control or submitted tests failed or the submission was unavailable. Pressure is the highest sampled level. GPU and swap reflect the whole Mac in GiB. The swap columns compare the starting measurement with the highest sample, including the starting value.

| Criteria | Model | Cases | Defects | Capped turns | Loop flags | Pressure | GPU allocated peak | GPU in use peak | Swap start → peak |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| KR-03, KR-05 | Qwen4 UD-Q4_K_M | 11/19 | N/A | 2 | 0 | Normal | 59.27 | 48.83 | 9.54 → 9.54 |
| KR-03, KR-05 | DeepSeek V4 Flash UD-IQ3_XXS | 11/19 | N/A | 0 | 0 | Normal | 109.75 | 99.34 | 9.54 → 9.54 |

## Trial records

Checked the candidate file hashes against the pinned installation manifests. Verified reviewer identity, score arithmetic, the saved selection and the scores reported by KI. All 14 existing trial records matched their original digests. Confirmed recovery of the managed 96,000-token Coder Next model and unchanged agent assignments.

| Criteria | Model | Run | Selected attempt's failed gates |
| --- | --- | --- | --- |
| KR-06 | Qwen4 UD-Q4_K_M | 3ab993ad2be44831a7b44338ad60b0aa | implementation, change, own tests, control |
| KR-06 | DeepSeek V4 Flash UD-IQ3_XXS | 40a815b4694343fc95f4fe44f6753471 | format, foundation, implementation, change, own tests, control |

## Comparison with the previous trials

| Model | December 16 | December 17 | Change in points | Cases before → after |
| --- | ---: | ---: | ---: | --- |
| Qwen4 35B A3B | 81.11 | 62.00 | −19.11 | 19/19 → 11/19 |
| DeepSeek V4 Flash 0731 | 64.22 | 54.22 | −10.00 | 11/19 → 11/19 |

- Qwen4 hit the output cap on attempts one and four. KI retained attempt three through the regression and final tie. It passed 4/4 baseline, 4/10 implementation and 3/5 change cases. Failures included shared and missing transaction IDs, category overrides, exclusions and recurring spend.
- DeepSeek read the project files on its first try. It wrapped every JSON submission in Markdown fences despite feedback. KI still ran the behavioral checks. The selected attempt passed 1/4 baseline, 7/10 implementation and 3/5 change cases. Failures included monthly filtering, overspending, negative transactions and recurring spend. Code and test hashes changed on every revision, but neither later revision improved the score.
- Both selected test suites failed against the submitted implementation and the reference implementation. Neither qualified for the defect detection checks. Both runs stopped after two consecutive attempts failed to improve the retained submission.
- Memory pressure stayed normal across 120 Qwen4 samples and 114 DeepSeek samples. Neither run showed swap growth. These measurements provide no evidence of memory exhaustion in these trials.
