# About & Manual implementation plan

1. Confirm the current labels and routes in the KI sidebar, Creator project library, revision reader, and iOS catalogue. Use the [KI README](../../README.md) and [agent handoff](../../AGENTS.md) as sources for the brief project background and directory descriptions.
2. Add the operator-facing manual to the existing KI dashboard navigation and link to it from Creator. Keep the manual read-only and use existing authenticated navigation. Use the live Creator root and project metadata for configured paths. Reuse runtime-home and checkout metadata where available. Display a labeled default or unavailable state when a path cannot be verified.
3. Write the spec lookup and update instructions against the current UI. Link to the Creator views instead of maintaining a second set of specs. Exercise the paths with an isolated test store, including an empty project and a project with a saved revision and a published component.
4. Verify deep links, reload, keyboard operation, path copying, missing metadata, and usability while optional services are stopped. Record the tested tree and evidence alongside this spec.
