# Unsloth integration plan

1. Pin the Apple Silicon server and GGUF revisions in the Mac setup inventory. Install independently of the existing runtime. Verify the archive and all individual weights in hidden staging directories before renaming either model directory.
2. Use the shared Unsloth directory as the runtime boundary. A bundle has one inference model and an optional size manifest. Give it a distinct ID on discovery. Validate launcher, files and requested runtime before releasing the single inference slot.
3. Keep the GGUF protocol for generation, tokenization, loaded context and evaluation. Use the Unsloth binary for both models. Use one sequence, flash attention and GPU fitting for DeepSeek. Keep the runtime and artifact in each evaluation fingerprint.
4. Test inventory, invalid switches, history and profile selection using isolated fixtures. At idle, install the hub and save the two profiles. Exercise each model separately. Check memory pressure and swap, then verify prior service settings, assignments and historical grades.

Rollback is per model. Return to the previous GGUF on llama.cpp or MLX weights on oMLX from Inference. No database conversion or replacement of original files is required.

## 1214 replacement

Archive both old bundles under the hidden shared retirement directory and save removed registration metadata in the private KI home. Use the existing Unsloth distribution with the 1214 Engram table memory-mapped and read lazily. Keep the expert weights on the host with a bounded Metal cache. Test the 128K profile at idle and record diagnostics separately from scores. Reuse only the existing synthetic project, rubric and grading workflow. A different launch recipe creates a distinct benchmark harness identity. Earlier results remain accessible through the history.

Allow up to 12 hours of socket inactivity for a 1214 turn, including benchmark calls. Retain the cancellation monitor and all default timeouts for other models. Use an 80 GiB expert cache on this host.
