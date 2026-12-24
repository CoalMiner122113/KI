# Runtime-scoped inference rings

2026-12-14 · platform/ki · 275ec691bbe35b45346f0e8e2322747c4e8ad977 with existing local changes. Source only. KI and its live inference process were left running unchanged.

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| MC-08, MC-09, MC-10 | platform/ki | `python3 -m unittest discover -s tests` | Exit 0, 137 tests. Includes five runtime tests covering incomplete artifacts, runtime mismatch before termination, missing executable, context limits, pinned settings, readiness, managed profiles and chat token accounting. |
| MC-08, MC-09 | platform/ki | `node --check ki/web/inference.js && node --check ki/web/app.js` | Exit 0. |
| MC-06, MC-08, MC-09, MC-10 | Temporary WebKit fixture | `bash browser.sh` | Exit 0. Seven GGUF choices across two pages, missing artifact, two MLX choices including one missing executable. No service actions during preview. Verified active indicators, per-runtime draft restoration, simulated transitions both ways, stop/start, keyboard, external discovery and independent status changes. |
| MC-08, MC-09 | Temporary WebKit fixture with checkout code and shared files | `PYTHONPATH=$HOME/Developer/KI/platform/ki bash browser.sh` | Exit 0. Only four Qwen entries for llama.cpp and one DeepSeek V4 Flash 0731 entry for oMLX. Setup needed with absent executable. Removing MLX entries in the fixture produced an empty ring, zero count and Add models link. |
| MC-10 | Temporary home | Inspect the read-only oMLX 0.8.5 disk image and generate the launch arguments and private settings against the shared DeepSeek bundle. | Exit 0. Verified interpreter and framework paths. Ejected image without executing the app. |
| MC-08, MC-09, MC-10 | platform/ki | `python3 scripts/check_specs.py --strict specs/005-model-cards` | Exit 0. No errors or warnings. |

The first staging suite omitted iOS fixtures and changed an external-listener error expected by a regression test. Restored the specific message and ran the complete suite in the checkout.

## Operator acceptance remaining

Install oMLX.app in Applications or use the Homebrew CLI. Qwen4 expects the previously tested b13056 llama-server under ~/.local/share/llama.cpp/b13056/. Apply the hub release separately. With inference idle, preview oMLX and check that the existing model remains active. Explicitly load DeepSeek and confirm loaded context and model ID at KI, test schema-constrained generation and tool calls, then switch back. Hardware load, memory use and SDD quality remain unverified. Discovery runs at hub startup and checks file structure, not model output.
