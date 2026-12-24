# MC-07 Desktop sync verification

2026-12-13 · 275ec69 with working tree changes

- python3 -m unittest discover -s tests passed 132 tests in staging, including refusal before runtime restart when estimated context exceeds capacity.
- node --check ki/web/inference.js, git diff --check and python3 scripts/check_specs.py --strict specs/005-model-cards passed.
- An isolated smoke.py run against OpenCode 1.19.6 retained both session IDs through simulated model and limit changes (32,768 to 65,536 to 16,384).
- After python3 ki_ctl.py install, live.py sync verified authenticated health and HTTP 401 without credentials. Three workspace sessions and two platform sessions synced to qwen38-flash-next-3bit with 65,536 context and 4,096 output. The live inference model stayed unchanged.
- Desktop still had a pending command permission request on its bundled server. Default server selection and live conversation refresh in Desktop remain unverified.

2026-12-13 follow-up. The provider default stayed on Flash after a switch to Coder. With a single-model whitelist, smoke.py verified both project catalogs, defaults, limits and session IDs across three configurations. All 132 tests passed. Desktop tabs remained on the bundled server with a pending Flash turn.
