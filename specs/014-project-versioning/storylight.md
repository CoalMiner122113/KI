# Storylight project

## Outcome

Run the local audiobook studio and make its reusable story-processing operations available to other KI projects through versioned contracts.

## Scope

- The Storylight service owns the studio, its API and the on-disk audiobook project library. Its source and local adaptations live in Storylight's existing Git checkout.
- The published tools cover text extraction, summarization, entity extraction, scene segmentation, image prompt suggestions, image rendering, and listing and opening projects. Their separate Git checkouts hold the catalog release source.
- Storylight's Ollama and ComfyUI integrations remain runtime dependencies of the service. A tool invocation that needs one of those backends must report when it is unavailable.

## Acceptance

- Creator shows the Storylight service and its published tools with exact catalog versions.
- A project can reuse a Storylight tool by version. A later tool release keeps that pin intact until explicitly upgraded.
- Check the API contracts, tool fixtures and service lifecycle in a disposable installation before activating a revised release. Preserve the existing library and current service during adoption.

## Existing releases

The initial project checkpoint records the currently published catalog combination. It records source commits where the release can be matched to Git. Live studio and tool integration QA is a separate review.
