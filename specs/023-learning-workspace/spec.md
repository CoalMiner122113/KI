# KI Learning Workspace

**Status** — Standalone Mac release installed and the existing library migrated. See [acceptance evidence](evidence/local-qa.md) for the release checks and remaining device QA. **Name** — KI Learning.

## Outcome

Turn a topic into a structured course on the Mac, then study it in short sessions on the Mac or iPhone. The MacBook’s local AI asks follow-up questions, builds the course, and reviews the generated material automatically. Download a whole course or individual modules to the iPhone and complete them offline, including the interactive exercises. Continue from either device after progress syncs.

## Standalone Mac service

- KI Learning runs on the Mac as an independently supervised service with its own loopback listener, release, configuration, database, and logs. The Learning service owns the browser workspace, course generation and review jobs, published revisions, progress, and device enrollment. Its Mac source has a dedicated project checkout and release record.
- **KI → Services → KI Learning** opens the local workspace and shows the service status and lifecycle controls. KI manages registration, monitoring, and local inference through its authenticated queue. The Learning service uses a Mac-only inference credential and its own local operator session. The existing native iPhone companion keeps its bundle identity and release workflow.
- Restarting KI leaves Learning running. During an inference outage, the Mac and enrolled phones can still browse published courses, download modules, and sync study activity. Jobs that need the model keep their checkpoint and show a retryable state. Restarting or upgrading Learning leaves KI and its other services running.
- The existing private HTTPS hostname and `/learning-device/v1/` routes continue serving the installed phone app. The private proxy forwards those routes directly to Learning’s loopback listener. Mac administration, inference, and service controls are available through their local endpoints.

## Move the installed library

- Migrate courses and drafts, job checkpoints, published module revisions, issue reports, sync events and cursors, library identity, and current device enrollment into Learning’s own store. Preserve versioned content, event ordering, token hashes and expiry, and pending phone activity. Existing phones reconnect using their saved address and credentials.
- Drain and verify the Mac browser’s pending study events before switching its origin. If an outbox cannot drain, retain it for authenticated retry after reconciliation and pause the cutover until its events are accounted for.
- Use a verified snapshot during a brief write pause. Switch routing only after the standalone store passes integrity checks, then allow one service to accept writes. An interrupted migration can resume safely. Before the new service accepts writes, a failed cutover can restore the prior route and writer. After new writes, preserve them through service rollback or a verified reverse transfer before reopening the original writer. See the [transfer contract](contract.md).

## First course

The learner starts with “I know the basics of AI and want to understand inference runtimes, pretraining, and post-training.” The questionnaire uses that starting point to ask about desired depth, familiarity with tools such as llama.cpp, and which concepts the learner wants to explain or apply by the end. The first session should begin beyond a general introduction to AI.

| Proposed module | Learning outcome | Example activity |
| --- | --- | --- |
| From prompt to output | Trace tokenization, prompt processing, and autoregressive decoding through an inference runtime. | Step through a prompt and watch the token sequence grow. |
| Running a model locally | Explain the roles of model files, quantization, model weights, KV cache, and CPU or GPU execution. Distinguish time to first token from generation throughput. | Change context length or quantization in an illustrative memory model and inspect the assumptions. |
| Pretraining data and objectives | Explain how data preparation, tokenization, and next-token prediction fit into a language model pretraining pipeline. | Compare prediction targets across a short token sequence. |
| Evaluating a base model | Explain what training loss and held-out evaluation measure and how validation data can be contaminated. | Classify sample records into training and evaluation sets and spot overlap. |
| Post-training | Compare supervised fine-tuning and preference-based methods such as DPO and RLHF. Explain which data and objectives each stage uses. | Match example input data and objectives to the appropriate stage. |
| From training to deployment | Distinguish changes to weights during training from changes to inference configuration and choose a diagnostic for an observed behavior. | Work through a scenario with a slow first token, high memory use, or poor instruction following. |

This sequence is a seed for the first course. The questionnaire can tailor it before generation. The same workflow supports other computer science topics and can generate a mindset, growth, or personal-development course on request. The latter should use practical exercises or reflection prompts suited to the topic and avoid presenting unverified claims as settled facts.

## Create and review a course

1. Enter a topic in the Mac workspace. The local model asks a short series of follow-up questions about prior knowledge, goals, preferred depth, or practical interests. Later questions use earlier answers. Allow free-text replies, optional questions to be skipped, and resuming a draft intake. The learner can correct the captured goal before requesting generation.
2. Generate a sequenced plan with measurable objectives, prerequisites where needed, and estimated session lengths. Generate the lesson text, visual exercises, flashcards, quizzes, and explanations for each module. Show generation and review status on the Mac and preserve completed work if a later stage fails.
3. Run deterministic structure and interaction checks plus a separate local AI review against the stated learning objectives, factual claims, visual assumptions, and answer explanations. Give the reviewer the candidate and available reference excerpts. The review should identify unsupported claims and disagreements between lesson text and exercises. Automatically revise and recheck flagged content within a bounded retry budget. Record the stage, model, and findings. If a material issue remains, keep the affected draft unavailable for study and show the reason and retry action.
4. Make a module available automatically once it passes. The learner can inspect the plan, review findings, and references without a manual approval gate. The Mac uses KI’s local inference. A stopped or unavailable model yields a retryable state. Course generation and study data stay on the learner’s devices.

## Study

- Aim for 10–15 minutes per session. Provide a concise lesson, a hands-on visual when it supports the objective, and a short knowledge check. Give an explanation after each quiz answer. Label illustrative simulations and show their assumptions where they affect the interpretation.
- Use interactions such as step-through diagrams, parameter controls, and matching exercises. Supply a keyboard and screen-reader accessible way to operate them and understand the result. Runnable learner code is deferred for the first release.
- Provide flashcards with answer reveal, self-rating, and a daily spaced review queue. Show quiz results and relevant lesson sections for missed questions. Display module progress and resume the last study position. Quiz results and card reviews leave the course sequence and contents fixed.
- Provide a **Report an issue** action tied to the exact lesson, exercise, or question revision. Submit online or queue on iPhone for sync. Use a local AI review to investigate material errors and validate repairs. Publish a new revision with a correction summary when warranted. If an issue cannot be repaired automatically, show its status and keep the prior revision and progress history available. Mark confirmed errors clearly on connected devices and when downloaded clients next sync.

## Download and sync

- Use a native iPhone companion and an authenticated private connection to the awake Mac. List reviewed courses and modules, support whole-course and individual-module downloads, and show what is ready for offline use. Show download/update failures and let the learner retry or remove downloaded content. Progress history remains available after removing and downloading course content again.
- Open a downloaded module after a cold launch in airplane mode with the Mac asleep. Its lesson, visuals, cards, quiz scoring and explanations work locally. Save study progress, card ratings, quiz attempts, and issue reports on the phone before showing them as recorded.
- Sync automatically when the app is open and the Learning service is reachable, with a visible sync status and retry. The Learning service owns course revisions and shared progress. Preserve pending activity across restarts, deduplicate retried submissions, and derive review schedules from merged card ratings. Keep historical attempts bound to the content revision used at the time. Preserve progress on unaffected items after a correction and mark changed assessments for review. Download and validate a replacement before switching to it.
- Keep generation and administration on the Mac. Enrolled phones can read published learning content and sync their own study data. Authentication expiry or a network interruption leaves downloaded material and unsent study activity usable.

## Deferred

Adaptive course sequencing, automatic expansion from study performance, document or link import, executable coding exercises, and public sharing can be specified later. Material factual corrections are part of the first release.

## Acceptance checks

| ID | Observable result |
| --- | --- |
| KL-01 | Enter the example AI topic and answer questions about background, depth, and goals. Later questions reflect an earlier answer. Resume the intake after reload. Generate a plan that covers local runtimes, pretraining, and post-training at the requested level. Repeat with a synthetic personal-development topic. |
| KL-02 | Generate the first course through KI’s local inference. Inject a wrong answer key and a material factual error in separate fixtures. Structure checks or the AI reviewer catch them, the repair path rechecks the revised material, and an exhausted retry keeps the failing draft unavailable. Eligible modules become available without a manual approval. |
| KL-03 | On the Mac, finish a lesson, operate a visual using keyboard controls, submit a quiz, view missed-answer explanations, rate a flashcard and see it scheduled. Reload and resume. Repeat a quiz and verify that its result leaves the course sequence fixed. |
| KL-04 | On an enrolled physical iPhone, download a single module and a whole course. Enable airplane mode, put the Mac to sleep, relaunch, and finish a lesson, visual, quiz and card review. Verify state survives a second relaunch. Check VoiceOver and large text in the offline session. |
| KL-05 | Study on both devices while disconnected, then reconnect. Repeat a sync after interrupting receipt handling. See each attempt and card rating once, matching due dates on both devices, and the same saved resume position after sync. |
| KL-06 | Queue a factual issue offline, sync it, and run the AI correction flow. Verify the corrected revision and correction summary appear, past attempts remain readable, unaffected progress survives, changed assessments prompt review, and an interrupted update leaves the old download usable. |
| KL-07 | Try the download and sync routes from an unenrolled device and with a revoked credential. Both are refused. Verify the enrolled phone still opens cached work and retains unsent progress while the Mac is unreachable or authorization has expired. |
| KL-08 | Interrupt generation and restart the Mac service. Recover from saved stage state without duplicate publications. Stop local inference and verify the app offers a retry with the draft retained. |
| KL-09 | Start, inspect, restart, and stop the registered Learning service from KI. Restart KI while Learning is running and compare supervisor identity, process, and readiness. Restart Learning while KI is running and verify KI and an unrelated service remain available. |
| KL-10 | Shut down or restart KI while Learning serves an enrolled client. Open the Mac study view, download through the existing private HTTPS route, and sync. Queue generation during the outage and retry from the saved stage when KI inference returns. |
| KL-11 | Migrate a populated fixture with revisions, review jobs, pending study events, and an enrolled phone. Reconnect from the installed app using the same URL and token. Preserve the library ID and cursor, replay pending events once, retain previous downloads, and resume the Mac at its synced position. |
| KL-12 | Interrupt migration before and after routing changes. Verify recovery without duplicate writers, event loss, or reverting the cursor. Exercise failed activation rollback and a post-write rollback path with new activity preserved. |
| KL-13 | Through the private hostname, verify the device token can use only the device routes. Verify that operator login, service lifecycle, and inference remain local, and that the rejected enrollments remain rejected after migration. |
