# Local inference and agent baseline

The operator can run inference and use a coding agent from this Mac with the already installed Metal runtime and GGUF weights. The MacBook Setup project remains the installation source of record. KI captures the operational contract that the private-access feature will build on.

| ID | Acceptance criterion |
| --- | --- |
| AC-001 | The Coder-Next server listens only on loopback at TCP port 18080 and advertises the alias `qwen3-coder-next` through `GET /v1/models`. |
| AC-002 | A completion and a streamed completion return their requested markers. Streaming ends with `[DONE]`. |
| AC-003 | A structured function call returns valid arguments, and a follow-up completion incorporates the supplied tool result. |
| AC-004 | OpenCode uses the loopback provider and can edit a disposable local project using the local model. Independent project checks verify the edit. |

Clients see a connection failure when the service is stopped and can retry after it is ready. Start with one inference slot and a 32K context, as configured in the existing launcher. Automatic model switching and remote tool access belong to later features.
