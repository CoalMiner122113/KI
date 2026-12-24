# Implementation plan

1. Add a loopback-only KI device listener and a versioned, scoped Creator API mounted at the existing tailnet hostname. Store hashed expiring tokens and manage them from Creator on the Mac.
2. Project only spec metadata and requested Markdown from Creator’s saved state. Store feedback separately from the project-state worker and bind submissions to a project and, when selected, a spec revision. Surface notes in the Mac workspace.
3. Build a SwiftUI client with Keychain enrollment, live project and spec navigation, the shared Markdown and Mermaid renderer in a local WebKit reader, and an explicit feedback composer.
4. Verify API boundaries and idempotency against a temporary KI home. Build the iPhone app and exercise the rendering and feedback workflow with synthetic data.
