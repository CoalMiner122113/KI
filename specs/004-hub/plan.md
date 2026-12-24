# Proposed build sequence

1. Finalize the open product choices and source-control a versioned API schema, workload manifests, state transitions and error examples. Define adapter capability discovery before UI controls.
2. Build the Mac catalog, listener discovery, ownership reconciliation and service supervisor. Exercise the occupied-port scenario first, using disposable listeners. Cover HUB-01 through HUB-03 and HUB-09.
3. Add durable runs, schedules, occurrence deduplication and status subscription. Verify clock changes, concurrency, wake and crash behavior for HUB-04 and HUB-05. Exercise FIFO execution, queued cancellation and model-switch waiting for HUB-12 and HUB-13.
4. Build overview and stable detail routes, tool registration, drafting and fixture execution. Use a deterministic fixture tool through the registry and selected inference service. Cover HUB-06 and HUB-07.
5. Exercise the same API from an independent client, render and check the operator UI, collect executable evidence per criterion, and commission fresh review. Verify the local portion of HUB-08.
6. Enable remote access in the downstream device feature. Verify enrolled-device authentication, revocation, reconnect and cellular operation on physical hardware.

## Requirements review

First integration is llama.cpp. Validate lock and wake behavior, tool workspace enforcement and model card identity alongside the catalog. Implement Storylight service management and the first service-linked tools after the llama.cpp baseline. Preserve Ollama and ComfyUI as independently managed services, with tool manifests declaring dependency links and controlled capability tags. Budget follows Windows recovery. The downstream iOS contract includes every operator action, with tool-specific mobile experiences. Verify login startup, the client-facing OpenAI-compatible endpoint, crash recovery, coalesced schedule overlaps and Python tool permissions against HUB-14 through HUB-18. Retention details, benchmark rubrics and the recovered budget workflow remain open. Track subsequent integrations in the [post-first-pass backlog](../../TODO.md).
