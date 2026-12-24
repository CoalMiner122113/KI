# KI Learning data and transfer contract

## Mac and device access

The Learning process binds to its own loopback port and exposes `GET /health` for KI’s service adapter. Mac operator APIs remain under `/api/v1/learning/` on the Learning origin, using a Learning-specific session cookie and signing key, exact local host checks, and same-origin mutation checks. KI owns service controls. Learning calls KI’s loopback inference API with a Mac-held inference client credential. Learning readiness and inference dependency readiness are separate.

The native app uses the existing private HTTPS hostname and `/learning-device/v1/` prefix with its device bearer token. That namespace exposes `GET catalog`, `GET module/<course>/<module>[/<revision>]`, `GET issues`, and `POST sync`. The private proxy preserves the configured host and complete path, terminating HTTPS before forwarding to the Learning listener. Match the configured host for device requests and verify token scope and expiry. Keep Mac operator, lifecycle, and inference routes outside that proxy mount. Token hashes and expiry are stored in the Learning database. The phone uses Keychain for the token and keeps course content and study events in application support.

## Course records

The catalog reports package format 1, a stable library ID and available courses. Each course groups published modules in order. Each module head names a revision, optional warning and correction, and current quiz IDs. Its package is one UTF-8 JSON object with plain-text lesson sections, references, flashcards, and multiple-choice quizzes with zero-based answer and section indices. A visual is optional and can contain a sequence of steps, labeled comparison cases with nonnegative values in a shared unit, or label and detail pairs for matching. All required offline content is in the package.

Module IDs stay fixed within a course. Each revision is immutable. Card and quiz IDs derive from their study content, so unchanged items keep prior activity. A new or changed assessment is listed for review. Quiz history retains its original revision and answer. The app verifies format, identity, revision, and structure before installing a package. A whole-course download validates the available modules before switching any of them.

## Study events

Each event uses a UUID, course ID, zero-based module index, module revision, and Unix time in milliseconds. Its kind is `resume`, `card`, `quiz`, or `issue`. A resume item names a study section. A card or quiz item names the exact assessment and its value is the chosen rating or answer index. An issue names the lesson, visual, or quiz question and carries report text.

Sync submits up to 50 durable events with the library ID and last received cursor. The Mac merges by event ID and returns up to 100 events, the next cursor, and whether further pages are available. A retry with the same event ID preserves the original event. Clients display resume position and card schedules using time followed by event ID as the deterministic order. The latest card rating schedules the next review in 1, 2, 4, or 7 days. Study results leave the course plan fixed.

## Migration and cutover

- The transfer inventory is the installed hub’s `learning_courses`, `learning_modules`, `learning_events`, `learning_issues`, and `learning_devices` records and the `learning_library_id` and `learning_device_host` settings. Transfer only Learning-owned data. Preserve event cursor values and their next allocation, module revisions, active and blocked job checkpoints, device digests, and expiry. A revoked or expired device stays unauthorized.
- Stage and validate the snapshot while Learning writes and job claims are paused. Finish the current local browser sync before the pause. Account for any source-origin browser outbox explicitly before switching origins. Keep the phone’s pending outbox on the phone to replay against the new service.
- The migration receipt identifies the source library, schema version, snapshot, destination, validation results, and cutover phase. It contains no credentials or study payloads. Repeating migration or recovery uses the same identity and cannot copy events twice or overwrite later writes.
- Switch the Tailscale backend and local workspace link after validation. Confirm the existing app can sync with its original library identity, token, and cursor. Keep at most one writer throughout cutover. Before the standalone service accepts writes, a failed activation can reopen the original snapshot and routes. After it accepts writes, roll back the release against the current store or transfer the newer data back and verify it before restoring the original writer.
