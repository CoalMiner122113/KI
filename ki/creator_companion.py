"""Creator library and change-spec access through scoped device enrollments."""

import hashlib
import json
import re
import secrets
import time
import uuid
from http import HTTPStatus
from urllib.error import HTTPError

from . import build_specs, creator, creator_catalog, project_versions

PREFIX = "/ki-device/v1/"
SCOPE = "creator"
AUTHOR = "creator-author"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def settings(hub, port):
    return {
        "host": hub.config("companion_host", ""),
        "port": port,
        "enrollments": hub.rows(
            "SELECT id,label,scope,expires,revoked FROM companion_enrollments WHERE scope IN (?,?) "
            "ORDER BY expires DESC,rowid DESC", (SCOPE, AUTHOR),
        ),
    }


def manage(hub, port, data):
    action = data.get("action")
    if action == "host":
        host = str(data.get("host", "")).strip().lower()
        if len(host) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){2,}ts\.net", host):
            raise ValueError("Enter the Mac’s Tailscale hostname ending in .ts.net.")
        hub.setting("companion_host", host)
    elif action == "enroll":
        if not port or not hub.config("companion_host", ""):
            raise ValueError("Start KI’s device listener and save the Tailscale hostname first.")
        label = creator._text(data.get("label"), "a device name", 80)
        scope = data.get("scope", SCOPE)
        if scope not in (SCOPE, AUTHOR):
            raise ValueError("Choose a supported Creator device access level.")
        token = secrets.token_urlsafe(32)
        with hub.lock, hub.db:
            hub.db.execute("INSERT INTO companion_enrollments VALUES(?,?,?,?,?,NULL)",
                           (uuid.uuid4().hex, scope, label, digest(token), int(time.time()) + 90 * 86400))
        return {**settings(hub, port), "token": token}
    elif action == "revoke":
        with hub.lock, hub.db:
            hub.db.execute("UPDATE companion_enrollments SET revoked=? WHERE id=? AND scope IN (?,?) AND revoked IS NULL",
                           (int(time.time()), data.get("id"), SCOPE, AUTHOR))
    else:
        raise ValueError("Unknown enrollment action")
    return settings(hub, port)


def authorized(hub, authorization):
    if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", authorization):
        return None
    rows = hub.rows(
        "SELECT id,scope FROM companion_enrollments WHERE digest=? AND scope IN (?,?) AND expires>? AND revoked IS NULL",
        (digest(authorization[7:]), SCOPE, AUTHOR, int(time.time())),
    )
    return rows[0] if rows else None


def fail(status, message):
    raise HTTPError("", status, message, None, None)


def documents(hub, project):
    groups = {}
    docs = {}

    def add(group, kind, title, key, markdown, status, *, visible=True):
        if not isinstance(markdown, str) or not markdown.strip():
            return
        doc = {"id": key, "title": title, "status": status, "markdown": markdown}
        docs[key] = doc
        if visible:
            collection = groups.setdefault(group, {"id": group, "kind": kind, "title": title, "versions": []})
            collection["versions"].append({key: doc[key] for key in ("id", "title", "status")})

    solution = project.get("solution") or {}
    draft = solution.get("draft")
    baseline = (project.get("project_baseline") or {}).get("markdown")
    for revision in [draft, *reversed(solution.get("history", []))]:
        if revision:
            add("project", "project", "Project spec", revision["revision"], revision.get("markdown"),
                f"Revision {revision['number']}")
    if baseline:
        add("project", "project", "Project spec", "baseline-" + digest(baseline), baseline, "Baseline")

    brief = project.get("brief") or {}
    if brief.get("markdown"):
        add("brief", "project", "Project brief", brief["revision"], brief["markdown"], "Brief",
            visible=not placeholder_brief(brief["markdown"]))

    components = project_versions.component_releases(project)
    owned = {(pin["kind"], pin["id"]) for pin in components}
    for pin in project.get("catalog_dependencies", []):
        key = pin["kind"], pin["id"]
        if project.get("repo") and key not in owned:
            try:
                checkout = creator_catalog.checkout_path(hub, *key)
            except ValueError:
                continue
            if str(checkout) == project["repo"]:
                components.append(pin)
    releases = {(pin["kind"], pin["id"]) for pin in components}
    apps = {row["id"]: json.loads(row["body"]) for row in hub.rows(
        "SELECT id,body FROM creator_ios_apps WHERE json_extract(body, '$.draft.project')=?", (project["id"],))}
    releases.update(("ios-app", target) for target in apps)
    items = {(item["kind"], item["target"]): item for item in project["specs"].values()}
    releases.update(key for key, item in items.items() if (item.get("refinement") or {}).get("version"))
    for kind, target in sorted(items.keys() | releases):
        group = f"{kind}/{target}"
        item = items.get((kind, target))
        if item:
            saved = item.get("requirements", {}).get("spec", {})
            document = item.get("document") or {}
            title = document.get("name") or saved.get("name") or target
            duplicate = bool(item.get("delivery") and (kind, target) in releases)
            label = f"Revision {item.get('number', len(item.get('history', [])) + 1)}"
            add(group, kind, title, item["revision"], document.get("markdown") or saved.get("markdown"),
                "Working spec · " + label, visible=not duplicate)
        if (kind, target) in releases:
            app = apps.get(target) if kind == "ios-app" else None
            if app and app.get("stage") != "published":
                draft = app["draft"]
                add(group, kind, draft["name"], "app-draft-" + target + "-" + creator_catalog.creator_ios._revision(app),
                    draft["spec"], "Working spec")
            for row in creator_catalog.rows_for(hub, kind, target):
                release = json.loads(row["body"])
                if kind == "ios-app":
                    title, markdown = release["name"], release["spec"]
                else:
                    spec = creator_catalog.published_spec(release, target)
                    title = spec.get("name", target)
                    markdown = spec.get("document_markdown") or spec.get("markdown") or spec.get("purpose")
                add(group, kind, title, f"release-{kind}-{target}-{row['version']}", markdown,
                    f"Published v{row['version']}")
        if item:
            for number, key in reversed(list(enumerate(item.get("history", []), 1))):
                previous = item.get("documents", {}).get(key)
                if previous:
                    previous = previous.get("document", previous)
                if previous is None:
                    try:
                        _, requirements = build_specs._load(hub, key)
                    except ValueError:
                        continue
                    previous = requirements["spec"]
                add(group, kind, previous.get("name", title), key, previous.get("markdown"), f"Revision {number}")
    for proposal in project.get("proposals", []):
        if not proposal.get("saved"):
            draft = proposal["draft"]
            spec = draft.get("spec") or {}
            add(proposal["id"], "proposal", spec.get("name") or draft.get("id") or "Proposed spec",
                proposal["id"], draft.get("markdown") or spec.get("markdown"), "Proposal")
    for row in project_versions.history(project):
        collection = groups.setdefault("checkpoints", {"id": "checkpoints", "kind": "project",
                                                       "title": "Project versions", "versions": []})
        collection["versions"].append({"id": "checkpoint-" + row["commit"], "title": "Project version",
                                       "status": f"Version {row['number']}"})
    return docs, list(groups.values())


def placeholder_brief(markdown):
    return not any(line.strip() and not line.lstrip().startswith("#") for line in markdown.splitlines())


def find_document(project, revision, docs, groups):
    if revision in docs:
        return docs[revision]
    for group in groups:
        if group["id"] == "checkpoints":
            for version in group["versions"]:
                if version["id"] == revision:
                    snapshot = project_versions.snapshot(project, revision.removeprefix("checkpoint-"))
                    return {**version, "markdown": snapshot["markdown"]}
    return None


def feedback(hub, project, data, enrollment):
    key = str(uuid.UUID(creator._text(data.get("id"), "a submission ID", 36)))
    kind = data.get("kind")
    if kind not in ("suggestion", "feedback"):
        raise ValueError("Choose suggestion or feedback.")
    revision = data.get("revision")
    if revision is not None:
        revision = creator._text(revision, "a spec revision", 200)
    note = creator._text(data.get("text"), "feedback", 4000)
    rows = hub.rows("SELECT enrollment,kind,revision,text FROM creator_feedback WHERE project=? AND id=?",
                    (project["id"], key))
    if rows:
        if rows[0] != dict(enrollment=enrollment, kind=kind, revision=revision, text=note):
            fail(HTTPStatus.CONFLICT, "This submission ID is already in use.")
        return {"id": key}
    doc = find_document(project, revision, *documents(hub, project)) if revision else None
    if revision and not doc:
        fail(HTTPStatus.CONFLICT, "This spec revision is unavailable. Reopen the project to review its current specs.")
    with hub.db:
        hub.db.execute("INSERT INTO creator_feedback VALUES(?,?,?,?,?,?,?,?)",
                       (project["id"], key, enrollment, kind, revision, doc["title"] if doc else None,
                        note, int(time.time())))
    return {"id": key}


def inbox(hub, project):
    return hub.rows(
        "SELECT f.id,f.kind,f.revision,f.title,f.text,f.created,e.label "
        "FROM creator_feedback f JOIN companion_enrollments e ON e.id=f.enrollment "
        "WHERE f.project=? ORDER BY f.created DESC,f.rowid DESC",
        (project,),
    )


def dispatch(hub, method, path, data, enrollment):
    bits = path.split("/")
    if bits == [SCOPE, "access"] and method == "GET":
        return {"author": enrollment["scope"] == AUTHOR}
    if bits[:2] == [SCOPE, "changes"]:
        if enrollment["scope"] != AUTHOR:
            fail(HTTPStatus.FORBIDDEN, "This device needs an authoring enrollment from Creator on the Mac.")
        return changes(hub, method, bits[2:], data)
    if bits == [SCOPE, "projects"] and method == "GET":
        return [{key: row[key] for key in ("id", "title")} for row in creator.projects(hub)]
    if len(bits) < 3 or bits[:2] != [SCOPE, "projects"]:
        fail(HTTPStatus.NOT_FOUND, "Unknown KI device route.")
    try:
        project = creator.load(hub, bits[2])
    except ValueError:
        fail(HTTPStatus.NOT_FOUND, "Creator project not found.")
    if project.get("archived"):
        fail(HTTPStatus.NOT_FOUND, "Creator project not found.")
    if method == "POST" and bits[3:] == ["feedback"]:
        return feedback(hub, project, data, enrollment["id"])
    if method == "GET" and len(bits) in (3, 5):
        docs, groups = documents(hub, project)
        if len(bits) == 3:
            return {"id": project["id"], "title": project["title"], "groups": groups,
                    "documents": [group["versions"][0] for group in groups]}
        if bits[3] == "specs":
            document = find_document(project, bits[4], docs, groups)
            if document:
                return document
    fail(HTTPStatus.NOT_FOUND, "Unknown KI device route or spec revision.")

def changes(hub, method, bits, data):
    """The phone can review and authorize execution of a saved spec on this Mac."""
    from . import change_specs

    if method == "GET" and not bits:
        result = change_specs.index(hub, include_library=False)
        return {"projects": [{"id": p["id"], "title": p["title"]} for p in result["projects"]],
                "targets": [t["id"] for t in result["targets"]],
                "changes": [{k: item[k] for k in ("id", "title", "status", "project", "revision")}
                            for item in result["changes"]]}
    if method == "GET" and len(bits) == 1:
        record = change_specs.get(hub, bits[0])
    elif method == "GET" and len(bits) == 3 and bits[1] == "revisions" and bits[2].isdigit():
        record = change_specs.get(hub, bits[0], int(bits[2]))
    elif method == "POST" and len(bits) == 1 and bits[0] in ("create", "save", "preview", "turn", "approve", "queue-review", "queue-from-chat"):
        # Accept authored content and concurrency tokens, keeping provider configuration,
        # dispatch and release controls on the operator listener.
        allowed = ("id", "project", "request_id", "base_revision", "title", "markdown",
                   "targets", "criteria", "decisions", "questions", "dependencies", "provider", "prompt", "preview_digest", "queue_token")
        try:
            record = change_specs.act(hub, bits[0], {key: data[key] for key in allowed if key in data})
        except change_specs.ConcurrentTurn as error:
            fail(425, str(error))
        if bits[0] == "queue-review":
            return record
        if bits[0] == "preview":
            return {key: record[key] for key in ("messages", "model", "provider", "preview_digest")}
    else:
        fail(HTTPStatus.NOT_FOUND, "Unknown change action.")
    public = ("id", "project", "revision", "title", "markdown", "status", "targets", "criteria",
              "decisions", "questions", "dependencies", "digest", "path")
    return {**{key: record[key] for key in public if key in record},
            "approved_commit": (record.get("approval") or {}).get("commit"),
            "history": [row["revision"] for row in record.get("history", [])],
            "runs": progress(record)}


def progress(record):
    groups = (record.get("execution") or {}).get("groups", [])
    result = []
    for group in groups:
        details = []
        if group.get("baseline"):
            details.append("Starting commit " + group["baseline"])
        if group.get("commit"):
            details.append("Candidate commit " + group["commit"])
        details.extend(group.get("files", []))
        details.extend(group.get("checks", []))
        for label in ("criteria", "delivery"):
            for label_id, receipt in group.get(label, {}).items():
                details.append(label_id + " · " + receipt["observation"])
        if group.get("candidate"):
            details.append("Candidate " + group["candidate"])
        if group.get("release"):
            details.append("Published version " + str(group["release"]["version"]))
        if group.get("builder_state"):
            details.append("Builder " + group["builder_state"])
        if group.get("reason"):
            details.append(group["reason"])
        result.append({"id": group["repository"], "state": group["state"], "evidence": details})
    return result
