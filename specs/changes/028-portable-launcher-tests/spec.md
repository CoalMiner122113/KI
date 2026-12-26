# Portable KI launcher tests

Verified on Linux and macOS · 2026-12-24 · `service/ki` in `platform/ki`

Exercise the real argument builder with synthetic files in the two launcher tests in [test_hub.py](../../../tests/test_hub.py). Preserve [HUB-09, HUB-10 and HUB-18](../../004-hub/spec.md) and [MC-10](../../005-model-cards/spec.md). Leave production code, installed software and Mac coverage unchanged.

| ID | Acceptance | Verification |
| --- | --- | --- |
| CC-01 | Both tests pass without installed models or inference software. Retain loopback, absence of caffeinate, 8192-token context and all five invalid context inputs. | Run both cases in a fresh home, check the fixture paths and review the assertions. |
| CC-02 | Run portable checks in a clean cloud checkout. Account for passes, failures, errors and skips. Identify every excluded test and its reason. | Compare full discovery with the portable run and retain unfiltered discovery on macOS. |
| CC-03 | Six Node checks pass and spec validation adds no errors. | Record exact commands, versions, exits and source revision for each host. |
| CC-04 | Provide the diff, outstanding risks and Mac verification steps. | Review changed paths and distinguish cloud observations from local diagnostics. |

See the [plan](plan.md), [tasks](tasks.md), [Mac baseline and dependency list](evidence/2026-12-24.md), [Linux results and exclusions](evidence/2026-12-24-linux.md) and [Mac verification](evidence/2026-12-24-mac.md).
