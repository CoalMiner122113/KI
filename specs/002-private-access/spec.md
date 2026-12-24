# Private device access and service operation

The operator can use KI from the Mac and enrolled personal devices, starting with the iPhone. The first remote client must support inference and resumable agent work. Assume private overlay networking, initially Tailscale, and a dedicated Standard macOS account for agent tasks as proposed in MacBook Setup.

| ID | Acceptance criterion |
| --- | --- |
| AC-101 | An enrolled iPhone on cellular can authenticate and obtain a local model response. The raw llama.cpp listener stays on loopback. |
| AC-102 | An authenticated iPhone user can start a task in an approved workspace, disconnect, reconnect, and see its result. |
| AC-103 | An unenrolled device or invalid credential cannot invoke inference or agent tools remotely. Agent work runs under a Standard account with access limited to its own files and explicitly shared projects. |
| AC-104 | Operators can start, stop and inspect services. A service crash recovers without duplicate listeners. Lock, logout, sleep, wake and reboot behavior are recorded with recovery steps. |
| AC-105 | An enrolled operator can run tools, manage services including explicit takeover, edit and promote tool code and change schedules through the API. Tool-specific mobile apps share this contract. |

Remote access is downstream. Availability requires the Mac to be awake with the user logged in. Screen lock preserves service operation.
