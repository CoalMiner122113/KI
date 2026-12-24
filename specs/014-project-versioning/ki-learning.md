# KI Learning

## Outcome

Create a course with the Mac’s local model and study it in short sessions on the Mac or iPhone. The Mac asks follow-up questions, plans the course, checks each module and publishes reviewed lessons, exercises and quizzes. The iPhone can download modules for offline study and synchronize progress later.

## Components

- **KI Learning service** owns the course library, generation and review jobs, Mac workspace, and device API. It uses KI’s inference queue and runs under its own supervisor.
- **Learning Companion** reads the service’s course packages, stores downloaded modules, and queues progress and issue reports for sync. Its app source and device build history are managed in the KI checkout.

## Acceptance

- A checked module is available to study on the Mac and download to iPhone. Unresolved review findings keep the affected module in draft.
- Published courses, downloads and sync continue while the KI hub is restarted or inference is unavailable.
- Existing course data, progress and private device enrollment survive service migration. Users can reconnect through the Mac’s existing Tailscale hostname.

The **KI Learning** service entry contains the full requirements for course creation, study, synchronization and the standalone runtime.
