# Tool Builder verification

On November 19, 2026, KI set and reported an active llama.cpp context of 131072 tokens for qwen3-coder-next. OpenCode used that model through KI in an isolated checkout. Qwen produced the builder prototype and the sandbox generator source. During integration the prototype’s synchronous privileged build route was replaced with the existing KI run queue, an unprivileged tool run, and an explicit operator action to import a reviewed candidate.

| Criteria | Outcome |
| --- | --- |
| TB-01 | Reopening the catalog preserved the single published builder version. Installing on the existing Mac catalog registered tool-builder v1. |
| TB-02 | Malformed replies and a missing run function were rejected in tests. Live generation completed through the restricted tool's inference bridge. |
| TB-03 | A completed run created a draft. A second import was rejected. Regression cases covered reserved IDs, incompatible schemas, incomplete runs and a network permission override attempt. |
| TB-04 | The generated word-count draft passed the supplied fixture. The run detail records the match. |
| TB-05 | Builder run 8b876639c170427aa95b4aa995dc281e generated word-count. Its draft returned 3 for “My local hub”. Published version 1 returned 4 for “A second independent fixture” through both direct and local-model invocation. |

The runtime suite passed 17 tests. The installed hub retained the example tool and the generation run for inspection.

The follow-on workflow/spec revamp adds structured definition fields and generated Markdown to the tool workspace, and persists them into drafts and published versions. The workflow canvas can switch the draft between Python and graph execution; graph mode runs through the existing KI queue. A synthetic graph exercised a pinned sum-values tool, a stubbed local model node and a condition branch. Python compilation and `git diff --check` passed after the revamp. The updated UI is installed and the KI `/health` endpoint returned ready; browser rendering was not verified.

WebKit opened the builder form, candidate-review run, generated tool workspace and published builder source. [Rendered builder form](evidence/builder.png). A fresh Qwen acceptance review reported no blockers. Its ID-validation suggestions were checked against the router and candidate function: new is reserved, tool-builder is protected, and a mismatched ID is rejected before parsing source or writing catalog state.
