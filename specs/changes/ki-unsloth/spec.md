# Unsloth for KI on Apple Silicon

Revision 1, 2026-12-17. Owner `service/ki`, platform/ki. Extends MC-08 through MC-12. Support the official Unsloth llama-server distribution as a separate managed runtime. The Mac setup owns the local executable and shared model storage.

| ID | Acceptance |
| --- | --- |
| US-01 | Install the official Unsloth macOS arm64 inference engine side by side with the existing binaries. Check its release digest. Pin Qwen4 35B A3B UD-Q4_K_M and DeepSeek V4 Flash 0731 UD-IQ3_XXS in /Users/Shared/Models/Unsloth. Verify every shard's SHA-256 and size against its pinned revision before publishing. Preserve original models for rollback. |
| US-02 | Expose Unsloth on the runtime wheel, managed profiles, model cards and evaluations. Only show complete Unsloth GGUF sets in its model ring. Keep drafts, projectors and incomplete sets out. Give the new quantizations separate IDs and preserve all historical grades. Never start inference when previewing a runtime. |
| US-03 | Use the pinned Unsloth program, KI's loopback listener, one sequence, Metal and matching GGUF tokenization. Check program, shards, context, managed process identity, active model and session guards. Preserve existing llama.cpp and oMLX routing. Advertise only the active model. |
| US-04 | Supply named 65,536 context profiles with 16,384 output, temperature 1.0 and top P 0.95 for both models. Test each alone on the Mac using synthetic prompts. Record the loaded context, reported tokens, memory pressure and swap. Check the prior model and active settings after testing. Do not change agent assignments unrelated to these two models. |

Use the [Unsloth DeepSeek guide](https://unsloth.ai/docs/models/deepseek-v4) 3-bit recommendation for 128 GB. Initially omit the extra speculative draft model and allow automatic GPU fitting. No increases to operating system memory limits. Verify short generation separately from full-window or extended QA claims.

## DeepSeek V4.1 Flash 1214

Supersede the active 0731 inventory in US-01 and US-04. Keep its prior measurements with the original versions. Follow the [1214 usage guide](https://unsloth.ai/docs/models/deepseek-v4.1-flash) for the new architecture.

| ID | Acceptance |
| --- | --- |
| US-05 | Retire MLX 2.4-bit and Unsloth UD-IQ3_XXS 0731 from model discovery, registration, profiles and inactive desktop entries. Keep rollback bundles outside active discovery and retain existing evaluation history. Do not modify other assignments. |
| US-06 | Verify all seven Unsloth 1214 UD-IQ3_XXS files against a pinned SHA-256 manifest. Use a distinct model ID, the pinned engine, one slot, SSD-backed Engram and bounded expert caching. Avoid forced full residency. Check actual context and generation before relying on the profile. |
| US-07 | Run a KI Benchmark 2.1 development trial with 131,072 context, 32,768 output, high effort, standard sampling and independent review. Report the result, memory observations, review status and any limitations. Verify restoration and historical integrity. |
