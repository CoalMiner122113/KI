# Creator Companion

Review Creator projects on iPhone and send a suggestion about the exact spec you were reading. For example, open a project’s current requirements, inspect its Mermaid flowchart, and send a note about a missing retry step. The note appears in that project on the Mac.

| ID | Acceptance |
| --- | --- |
| CC-01 | On iPhone, connect to the Mac’s private KI HTTPS hostname using a Creator enrollment. Browse active projects, current specs and saved revisions. Read Markdown with headings, tables, lists and code, and see Mermaid diagrams render locally with a source fallback. |
| CC-02 | Submit a suggestion or feedback at project or spec level. The Mac project displays the note and its original revision. Resending the same submission after a lost response yields one receipt and one note. |
| CC-03 | KI exposes a shared companion namespace through one private Tailscale Serve hostname. An expired or revoked enrollment loses access. Device credentials grant only Creator reading and feedback. The device listener exposes no operator, inference, or service-control routes. |
| CC-04 | Mac Creator remains authoritative for revisions, approvals and builds. Incoming notes enter the project’s iPhone feedback panel for operator review and trigger no Creator jobs. The existing Learning endpoint continues to work independently. |

The app reads live data over the private connection. The first version supports iPhone with iOS 17 or newer.

The [versioned spec library](../025-creator-spec-library/spec.md) groups component specs by kind. The reader defaults to the newest spec and lets the operator select an earlier revision.

## Author enrollments

CC-03 describes the default read-and-feedback enrollment. An explicit creator-author enrollment adds canonical change creation, revision, model authoring and approval for execution. The Mac continues to enforce revision identity and owns execution and deployment. See [SD-05](../026-spec-driven-ki/spec.md).
