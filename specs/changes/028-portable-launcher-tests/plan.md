# Plan

[ki.service](../../../ki/service.py) builds its inventory at import time. A fresh home hides the launcher but leaves shared models visible. The command builder checks the context, model and executable before returning arguments.

Use one temporary fixture scoped to the two test methods, following [the runtime catalogue tests](../../../tests/test_runtime_catalog.py). Create a single `.gguf` file containing `b"GGUF"` and an executable stub under a temporary directory. Temporarily replace `ki.service.root`, `models` (only `qwen3-coder-next`) and `binary`. Restore all three even on failure. Inspect the returned executable and model path without launching anything. Keep the real file, permission and context checks.

## Verification

Use Python with SQLite and IANA time zone data, Git, Node, executable temporary storage and loopback sockets. The baseline used standard-library Python and Node modules. From the repository root run the following on each host.

```sh
git status --short --branch
git rev-parse HEAD
python3 --version
node --version
HOME="$(mktemp -d)" python3 -B -m unittest discover -s tests -p test_hub.py -k test_launcher -k test_context -v
HOME="$(mktemp -d)" python3 -B -m unittest discover -s tests -v
node --test tests/evaluation_scores.cjs
python3 scripts/check_specs.py
python3 scripts/check_specs.py --strict specs/changes/028-portable-launcher-tests
git diff -- tests/test_hub.py
```

On the Mac, allow loopback and nested sandbox execution. Expect all 167 baseline tests to run after the fixture change. No installed launcher link should be needed.

In the cloud, start from the verified public revision. Record the OS and check for `/usr/bin/sandbox-exec` and `/usr/sbin/lsof`. Run discovery before selecting exclusions. Use the [dependency list](evidence/2026-12-24.md) to review failures. Report any new failure separately. Keep any confirmed exclusions in the cloud invocation only. Never substitute an unrestricted runner for the sandbox or skip whole modules.
