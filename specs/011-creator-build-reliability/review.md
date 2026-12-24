# Pre-implementation QA

- The calendar failure data distinguishes candidate envelope failures from source errors. Requiring the model to echo approved schemas adds a failure condition, so the constrained envelope carries only source.
- Keep previous Tool Builder versions callable. Put Creator's generation protocol on a revision-scoped queued run so existing catalog and direct builder workflows keep their existing inputs and result schema.
- Put the context check before dispatch. A configured window can exceed the current slot and a model's native support. Retain output reserve in the admission check and keep diagnostic metadata free of prompt text.
- An agent writing source must have a recovery path when generation never registered a candidate. Bind staging to the approved revision and check import within the same preflight, fixture, and publication gates.
- Demo Calendar with an offline synthetic fixture. A fixture which creates a real Calendar calendar is live integration work. A plan with that work requires a declared dependency and remains blocked until that capability is defined. The initial detection covers the Calendar case and does not infer arbitrary OS capabilities.
- Treat the automated attempt as deterministic workflow evidence. QA may propose a correction but it cannot override the contract, the missing integration, or the operator approval.

## Verification after implementation

- All 52 regression tests passed. Fixtures exercised a malformed response, invalid generated Python repaired in one attempt, a repeated generation failure, context admission, recovery from a failed first candidate through a staged checkout, and rejection of a stale approval.
- An isolated instance of the installed KI hub used the live local Qwen3-Coder-Next model. It passed actual plan QA, returned a schema-constrained candidate on the first attempt, and produced matching synthetic fixture evidence. The request used 656 prompt tokens against the observed 131,072-token active window.
- The installed Test project reports the missing Calendar integration for the existing approved plan. The separate offline Calendar fixture returned a deterministic result. The existing Calendar spec and approval remain available for review.
