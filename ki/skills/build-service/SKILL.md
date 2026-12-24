---
name: build-service
description: Plan a new KI service when a change needs a managed process with a loopback listener.
---

For a new service, include a contract in the proposal's builds array with kind "service", a lowercase id, spec, and an unprivileged loopback port. The spec includes name, purpose, inputs and outputs (JSON Schemas), side_effects, permissions, failure_modes and acceptance. KI supplies the standard input-to-output graph if workflow is omitted. Specify dependencies using the approved kind/id of each component. Include an accompanying tool contract if the request needs a callable client. KI checks candidates in isolation. Publishing and starting the service are operator actions.
