# KI About & Manual

**Status** — Draft for review. [Implementation plan](017-about-manual/plan.md) · [Ordered tasks](017-about-manual/tasks.md)

## Outcome

An operator can open **About & Manual** from KI, learn what runs on the Mac, find the right specification in Creator, and identify the directory and revision workflow before making a change.

## Navigation

- Add **About & Manual** to the main KI sidebar with a stable link that survives refresh. Give the page four section links: **About KI**, **Find a spec**, **Update a spec**, and **Directories**. Give Creator a link back to the manual. Keep the manual usable when inference, OpenCode, Storylight, or an individual project is unavailable.
- Make **Open Creator** the primary link in **Find a spec**. Explain the path **Creator → Projects → choose a project → Review Specs → Project spec**. In the project's spec library, explain where to find component specs, earlier revisions, and **Versions** when available. If the project has no spec yet, explain how to request a draft in Creator chat.
- Link to **Creator → KI Catalog** for published tools, services, and iOS apps. Explain how to select a published version and find its owning project. When a project or catalogue view is unavailable, preserve the link to Creator and explain the relevant prerequisite when KI knows it.

## About KI

Explain that KI is the local AI hub on the Mac. It manages local inference, service operation, tools, schedules, and development workflows. Creator holds project requirements, plans, acceptance evidence, and version records. Use Storylight as a concrete example: the Mac studio owns the books and processing, while the iPhone companion reads offline snapshots and can send feedback for Mac review.

## Update a spec

| What the operator wants to change | Guidance in the manual |
| --- | --- |
| Creator project requirements | Open the current **Project spec**, describe the change in project chat, and review the proposed revision and its acceptance checks. Approve the revision when ready. Use the project's displayed workflow for planning, QA, and build. |
| A component with its own editable spec | Open the component spec and use **Edit spec → Save requirements revision** where available. Review any checkout edits through Creator's **Read checkout edit** action where offered. For a published artifact, start from its catalogue entry and select the appropriate refinement action. |
| An iOS app candidate | Open the entry under **KI Catalog → iOS Apps**, review the draft or published baseline, and use **Edit draft** or **Edit or refine draft**. Save a draft revision, then record build and device QA against that revision. |
| Repository-maintained KI specifications | Open the KI source checkout, locate the feature under `specs/`, and update the spec and affected plan, tasks, or acceptance criteria. Review and commit the change in the owning repository. Use the Creator workflow for an active Creator-managed revision. |

Explain what saving, approval, QA, build, publication, and installation mean. Distinguish the project-level flow from older projects that display separate **Task**, **QA**, and **Build** steps. Show the relevant path for each project type without implying that a Markdown edit approves or publishes a release.

## Directories

| Location | What the manual explains |
| --- | --- |
| KI source checkout, including `specs/` | KI source and repository-maintained specifications. Show the current checkout when KI can verify it. |
| Creator project root and selected project checkout | Default `~/Developer/KI Projects/`. Show the configured root and the exact checkout from project metadata when available. Point to the project spec under `specs/project-spec.md` when materialized, and to the project version manifest when present. |
| App source checkouts | Identify Storylight iOS at `ios/StorylightCompanion/` under KI and the separately versioned Mac studio checkout at `storylight/` in the current setup. Use recorded locations where available. |
| MacBook Setup | Identify the sibling repository as the home for Mac setup, model inventory, and local agent configuration. |
| KI runtime home | Identify the current runtime home separately from source. The normal installed location is `~/Library/Application Support/KI`. Explain that it contains live application state. |

Mark whether each location is a configured value, a default, or unavailable. Offer **Copy path** for resolved local directories. Limit the page to known directory metadata for an authorized operator. A directory row does not provide filesystem browsing or reveal credential contents.

### Directory metadata contract

The read-only operator endpoint is `GET /api/v1/manual/directories`. Its optional `project` parameter selects an existing Creator project ID. A missing, unknown, or archived ID yields the standard directory rows without a selected project. There is no caller-supplied filesystem path.

Resolve KI source from the installer's recorded checkout, Creator root from its current configuration, and runtime home from the running KI instance. Resolve MacBook Setup as the fixed `Macbook Setup` sibling of verified KI source. Resolve app source from the known Storylight paths under KI. A missing or unverifiable location has an explicit unavailable state. Check only existence and file type for the displayed source anchors, and use the existing Creator checkout-ownership check for the selected project. Show filenames for its known project spec and version manifest when present. These intentionally bounded metadata checks can reach the configured project root and the documented checkout locations beyond the runtime home.

The endpoint returns the display label, directory path, origin, and availability for each known location, plus visible Creator project IDs and titles for navigation. An authorized operator can copy an available path. The endpoint returns no file contents, credentials, or undisclosed directory entries and performs no writes or service operations. KI's existing hash router provides the stable `/#about` entry and section links. Creator runs inside KI; local model and separate app services are optional for this manual.

## Acceptance

| ID | Check |
| --- | --- |
| MANUAL-01 | Open the manual from the KI sidebar, navigate to each section, refresh, and reach Creator and the manual again from their links. Repeat with model and app services stopped. |
| MANUAL-02 | Using the manual, find the current spec, revision history, and an exact published artifact version in a fixture Creator project. Also find the draft instructions for an empty project. |
| MANUAL-03 | Use the documented revision path to submit and review a fixture project change. Verify that the prior revision is still visible. Confirm that the manual matches the separate component and iOS catalogue flows. |
| MANUAL-04 | Change the configured Creator root in an isolated KI instance and verify that **Directories** reflects it. Check that the page distinguishes the source checkout, project checkout, and runtime home and handles missing paths without exposing private file contents. |
| MANUAL-05 | Verify keyboard navigation, copy feedback, and narrow-screen readability. Confirm that viewing the manual makes no project, release, or service changes. |
