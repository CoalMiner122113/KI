"""Canonical, revision-bound changes across KI and Creator project checkouts."""

import json
import re
import time
import uuid
from graphlib import CycleError, TopologicalSorter

from . import build_specs, builder_skills, change_models, draft_contracts, creator, creator_companion, creator_models, creator_repo as repo, draft_reviews, ownership
from .project_versions import digest

CONTENT = ("id", "revision", "project", "title", "markdown", "criteria", "targets", "decisions",
           "questions", "dependencies", "builder_revision", "builder_digest")
PROCESS = uuid.uuid4().hex


class ConcurrentTurn(repo.Conflict):
    """A previous delivery of the same request is still generating the proposal."""


def initialize(hub):
    with hub.lock:
        if getattr(hub, "_change_schema", False):
            return
        with hub.db:
            hub.db.executescript("""
                CREATE TABLE IF NOT EXISTS change_specs(
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, body TEXT NOT NULL, updated REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS change_revisions(
                    change_id TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY(change_id,revision));
                CREATE TABLE IF NOT EXISTS change_approvals(
                    change_id TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
                    PRIMARY KEY(change_id,revision));
                CREATE TABLE IF NOT EXISTS change_queue_reviews(
                    token TEXT PRIMARY KEY, change_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    digest TEXT NOT NULL, context TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS spec_draft_reviews(
                    id TEXT PRIMARY KEY, process TEXT NOT NULL, fingerprint TEXT NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS change_requests(
                    id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, change_id TEXT NOT NULL,
                    state TEXT NOT NULL, details TEXT NOT NULL, revision INTEGER);
            """)
        hub._change_schema = True


def _checkout(hub, project):
    if project == "ki":
        path = ownership.platform(hub)
        root = repo.git(path, "rev-parse", "--show-toplevel").decode().strip()
        if str(path.resolve()) != root:
            raise repo.Conflict("KI platform ownership no longer matches the Git root")
        return path.resolve()
    record = creator.load(hub, project)
    if record.get("archived"):
        raise ValueError("Archived projects are read-only")
    if not record.get("repo"):
        raise ValueError("Provision the project's Git checkout in Creator first")
    return repo.checkout(record)


def _read(hub, change_id, revision=None):
    if revision is None:
        sql, params = "SELECT body FROM change_specs WHERE id=?", (change_id,)
    else:
        sql, params = "SELECT body FROM change_revisions WHERE change_id=? AND revision=?", (change_id, revision)
    rows = hub.rows(sql, params)
    if not rows:
        _restore(hub, change_id=change_id)
        rows = hub.rows(sql, params)
        if not rows:
            raise ValueError("Change spec or revision not found")
    return json.loads(rows[0]["body"])


def _execution(hub, record):
    if record.get("approval"):
        from . import change_execution
        progress = change_execution.status(hub, record)
        states = {group["state"] for group in progress["groups"]}
        if states == {"delivered"}:
            record["status"] = "delivered"
        elif "blocked" in states:
            record["status"] = "blocked"
        elif "building" in states or "submitted" in states:
            record["status"] = "building"
        elif "superseded" in states:
            record["status"] = "superseded"
        elif "review" in states:
            record["status"] = "review"
        record["execution"] = progress
    return record


def _summary(record):
    return {k: record[k] for k in ("id", "project", "title", "revision", "status", "targets", "updated", "path")}


def get(hub, change_id, revision=None):
    initialize(hub)
    record = _read(hub, change_id, revision)
    record["history"] = [dict(row) for row in hub.rows(
        """SELECT revision,json_extract(body,'$.digest') AS digest,json_extract(body,'$.status') AS status,
                  json_extract(body,'$.updated') AS updated
           FROM change_revisions WHERE change_id=? ORDER BY revision DESC""", (change_id,))]
    record["runs"] = [json.loads(row["body"])["approval"] for row in hub.rows(
        "SELECT body FROM change_approvals WHERE change_id=? ORDER BY revision DESC", (change_id,))]
    record["pending_proposals"] = [{"request_id": row["id"], **json.loads(row["details"])} for row in hub.rows(
        "SELECT id,details FROM change_requests WHERE change_id=? AND state='proposed'", (change_id,))]
    return _execution(hub, record)


def _features(hub):
    root = ownership.platform(hub)
    for spec in sorted((root / "specs").glob("[0-9][0-9][0-9]-*/spec.md")):
        relative = spec.relative_to(root).as_posix()
        content = repo.read(root, relative)
        if content is None:
            continue
        lines = content.decode().splitlines()
        title = next((line[2:].strip() for line in lines if line.startswith("# ")), spec.parent.name)
        yield {"id": "feature-" + spec.parent.name, "project": "ki", "kind": "feature", "title": title,
               "status": "Feature requirements", "path": relative}


def _project_library(hub, project):
    docs, groups = creator_companion.documents(hub, project)
    for group in groups:
        for row in group["versions"]:
            key = "legacy-" + digest([project["id"], row["id"]])
            yield ({"id": key, "project": project["id"], "kind": group["kind"], "group": group["id"],
                    "group_title": group["title"], "title": row["title"],
                    "status": row["status"], "revision": row["id"]}, docs, groups)


def library_document(hub, key):
    if key.startswith("feature-"):
        for row in _features(hub):
            if row["id"] == key:
                return {**row, "markdown": repo.read(ownership.platform(hub), row["path"]).decode()}
    else:
        for item in creator.projects(hub):
            project = creator.load(hub, item["id"])
            for row, docs, groups in _project_library(hub, project):
                if key == row["id"]:
                    doc = creator_companion.find_document(project, row["revision"], docs, groups)
                    return {**row, "markdown": doc["markdown"]}
    raise ValueError("Library document not found")


def index(hub, *, include_library=True):
    initialize(hub)
    issues = _restore(hub)
    projects = creator.projects(hub)
    library = []
    if include_library:
        library.extend(_features(hub))
        for project in projects:
            library.extend(row for row, _, _ in _project_library(hub, creator.load(hub, project["id"])))
    return {"changes": [_summary(_execution(hub, json.loads(row["body"]))) for row in
                        hub.rows("SELECT body FROM change_specs ORDER BY updated DESC")],
            "projects": [{"id": "ki", "title": "KI platform"}, *projects],
            "targets": [{k: component[k] for k in ("id", "repository", "paths", "workflow")}
                        for component in ownership.components(hub)],
            "library": library, "issues": issues, "settings": change_models.settings(hub)}


def _strings(value, label, limit=1024):
    if not isinstance(value, list) or len(value) > 64:
        raise ValueError(f"Supply up to 64 entries for {label}")
    if any(not isinstance(v, str) or not v.strip() or len(v) > limit for v in value):
        raise ValueError(f"Each {label} entry must contain up to {limit} characters")
    return list(dict.fromkeys(v.strip() for v in value))


def _edges(value):
    if not isinstance(value, list) or len(value) > 256:
        raise ValueError("Supply up to 256 component dependencies")
    edges = []
    for edge in value:
        if (not isinstance(edge, dict) or set(edge) != {"target", "requires"} or
                any(not isinstance(v, str) or len(v) > 1024 for v in edge.values())):
            raise ValueError("Each dependency must identify its target and prerequisite")
        if edge not in edges:
            edges.append(edge)
    return edges


def _validate_graph(record):
    graph = TopologicalSorter()
    for edge in record["dependencies"]:
        if edge["target"] not in record["targets"] or edge["requires"] not in record["targets"]:
            raise ValueError("Every dependency must refer to a target reviewed in this change")
        graph.add(edge["target"], edge["requires"])
    try:
        graph.prepare()
    except CycleError as error:
        raise ValueError("Remove the cycle in the target dependency order") from error


def _document(old, data, change_id):
    previous = old or {}

    def field(name, default):
        return data.get(name, previous.get(name, default))

    title, markdown = field("title", ""), field("markdown", "")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("Enter a change title of up to 200 characters")
    if not isinstance(markdown, str) or len(markdown.encode()) > 180000:
        raise ValueError("Requirements must be Markdown under 180 KB")
    builder = field("builder_revision", None)
    if builder is not None and (not isinstance(builder, str) or not re.fullmatch("[a-f0-9]{32}", builder)):
        raise ValueError("Choose a saved builder revision")
    doc = {"id": change_id, "project": field("project", "ki"), "title": title.strip(), "markdown": markdown,
           "builder_revision": builder, "builder_digest": field("builder_digest", None) if builder else None,
           "dependencies": _edges(field("dependencies", [])), "revision": previous.get("revision", 0) + 1}
    if old and old["project"] != doc["project"]:
        raise repo.Conflict("The change already has an owning project")
    for name in ("targets", "criteria", "decisions", "questions"):
        doc[name] = _strings(field(name, []), name)
    if any(not re.fullmatch(r"(service|tool|ios-app)/[a-zA-Z0-9][a-zA-Z0-9._-]*", t) for t in doc["targets"]):
        raise ValueError("Choose a component ID with its catalogue kind")
    return {**doc, "path": f"specs/changes/{change_id}/spec.md", "digest": digest(doc),
            "status": "draft", "approval": None, "updated": time.time(), "turns": previous.get("turns", [])}


def _file(record):
    metadata = {k: record[k] for k in CONTENT if k != "markdown"}
    return ("---\n" + json.dumps(metadata, ensure_ascii=False, indent=2) + "\n---\n\n" +
            record["markdown"]).encode()


def _decode_file(markdown):
    """Only the KI change header has identity. Ordinary Markdown imports stay free-form."""
    if not isinstance(markdown, str) or not markdown.startswith("---\n{"):
        return None
    header, boundary, body = markdown[4:].partition("\n---\n\n")
    if not boundary:
        return None
    try:
        meta = json.loads(header)
    except ValueError:
        return None
    if not isinstance(meta, dict) or not all(k in meta for k in ("id", "project", "revision")):
        return None
    if not isinstance(meta["id"], str) or not re.fullmatch(r"chg-[0-9a-f]{32}", meta["id"]):
        raise ValueError("Invalid change ID in imported Markdown")
    if type(meta["revision"]) is not int or meta["revision"] < 1:
        raise ValueError("Invalid base revision in imported Markdown")
    return {**{k: meta[k] for k in CONTENT if k in meta}, "markdown": body}


def _recover_document(raw, project, key):
    meta = _decode_file(raw.decode())
    if meta is None or meta["id"] != key or meta["project"] != project:
        raise repo.Conflict("Repair the owner or change ID")
    draft = _document(None, meta, key)
    draft["revision"] = meta["revision"]
    draft["digest"] = digest({k: draft[k] for k in CONTENT})
    if _file(draft) != raw:
        raise repo.Conflict("Review the externally edited document header")
    return draft


def _recover_history(hub, root, draft):
    """Rebuild approved Git snapshots for reading; runtime grants require a new approval."""
    path = draft["path"]
    log = repo.git(root, "log", "--first-parent", "--format=%H", "--", path, required=False) or b""
    for commit in log.decode().splitlines():
        raw = repo.git(root, "show", f"{commit}:{path}", required=False)
        if raw is None:
            continue
        try:
            previous = _recover_document(raw, draft["project"], draft["id"])
        except ValueError:
            continue
        if previous["revision"] == draft["revision"] and previous["digest"] == draft["digest"]:
            draft["source_commit"] = commit
        if previous["revision"] >= draft["revision"]:
            continue
        previous.update(source_commit=commit, status="historical")
        hub.db.execute("INSERT OR IGNORE INTO change_revisions VALUES(?,?,?)",
                       (previous["id"], previous["revision"], json.dumps(previous)))


def _restore(hub, change_id=None):
    """Discover canonical Git/working files in a new KI runtime; execution requires a local approval."""
    if change_id is not None and (not isinstance(change_id, str) or not re.fullmatch(r"chg-[0-9a-f]{32}", change_id)):
        return
    issues = []
    with hub.lock:
        known = {row["id"]: row["project"] for row in hub.rows("SELECT id,project FROM change_specs")}
        projects = ["ki", *[row["id"] for row in creator.projects(hub)]]
        for project in projects:
            if project != "ki" and not creator.load(hub, project).get("repo"):
                continue
            try:
                root = ownership.platform(hub) if project == "ki" else _checkout(hub, project)
                folder = repo.file_path(root, "specs/changes")
            except (ValueError, OSError):
                continue
            for path in folder.glob((change_id or "chg-*") + "/spec.md"):
                key = path.parent.name
                if known.get(key) == project or not re.fullmatch(r"chg-[0-9a-f]{32}", key):
                    continue
                try:
                    if key in known:
                        raise repo.Conflict(f"The change already belongs to project {known[key]}")
                    raw = repo.read(root, path.relative_to(root).as_posix())
                    if raw is None:
                        continue
                    draft = _recover_document(raw, project, key)
                except (ValueError, OSError) as error:
                    if change_id == key:
                        raise
                    issues.append({"project": project, "id": key, "path": path.relative_to(root).as_posix(),
                                   "reason": str(error)})
                    continue
                with hub.db:
                    _recover_history(hub, root, draft)
                    _store(hub, draft)
                known[key] = project
    return issues


def _import_data(data):
    meta = _decode_file(data.get("markdown"))
    if meta is None:
        return data
    if data.get("id", meta["id"]) != meta["id"] or data.get("project", meta["project"]) != meta["project"]:
        raise repo.Conflict("The imported document belongs to a different change or project")
    if data.get("base_revision", meta["revision"]) != meta["revision"]:
        raise repo.Conflict("The imported document was written against another revision")
    return {**data, **meta, "base_revision": meta["revision"]}


def _builder_input(hub, revision):
    row, _ = build_specs._load(hub, revision)
    return row, digest({"kind": row["kind"], "target": row["target"], "body": json.loads(row["body"])})


def _targets(hub, record):
    planned = builder_skills.contracts(builder_skills.read(record["markdown"]))
    if set(planned) - set(record["targets"]):
        raise ValueError("Every planned component must appear in the approved targets")
    if planned and record["builder_revision"]:
        raise ValueError("A legacy builder revision already supplies this contract")
    if planned:
        from . import service_builder
        inventory = service_builder.inventory(hub)
        occupied = set(inventory["tools"]) | {s["id"] for s in inventory["services"]}
        occupied.update(r["id"] for r in hub.rows("SELECT id FROM service_candidates"))
        occupied.update(c["id"].split("/", 1)[1] for c in ownership.components(hub))
        for item in planned.values():
            if item["id"] in occupied and not build_specs.previous_candidate(hub, item["kind"], item["id"], record["id"]):
                raise ValueError("A planned component already exists: " + item["id"])
            if item["kind"] == "service":
                service_builder.validate_candidate_id(item, inventory)
    if record["builder_revision"]:
        row, source_digest = _builder_input(hub, record["builder_revision"])
        if source_digest != record["builder_digest"]:
            raise repo.Conflict("The stored builder contract changed since this spec was saved")
        target = row["kind"] + "/" + row["target"]
        if record["targets"] != [target]:
            raise ValueError("The builder revision must match this change's single target")
        return [{"id": target, "repository": row["kind"] + "s/" + row["target"], "paths": []}]
    return [{"id": target, "repository": target, "paths": []} if target in planned else ownership.resolve(hub, target)
            for target in record["targets"]]


def _store(hub, record):
    encoded = json.dumps(record)
    hub.db.execute("REPLACE INTO change_specs VALUES(?,?,?,?)",
                   (record["id"], record["project"], encoded, record["updated"]))
    hub.db.execute("REPLACE INTO change_revisions VALUES(?,?,?)", (record["id"], record["revision"], encoded))


def _finish(hub, key, record):
    hub.db.execute("UPDATE change_requests SET state='done',details='{}',revision=? WHERE id=?",
                   (record["revision"], key))


def _key(value):
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as error:
        raise ValueError("Supply a UUID request_id for this operation") from error


def _request(hub, key):
    rows = hub.rows("SELECT * FROM change_requests WHERE id=?", (key,))
    return rows[0] if rows else None


def _request_state(hub, key, state, details):
    with hub.db:
        hub.db.execute("UPDATE change_requests SET state=?,details=? WHERE id=?",
                       (state, json.dumps(details), key))


def _base(record, data):
    if type(data.get("base_revision")) is not int or data["base_revision"] != record["revision"]:
        raise repo.Conflict(f"The spec is at revision {record['revision']}. Review both edits and retry.")


def _preview(hub, record, data):
    inventory = {target["id"]: target for target in ownership.components(hub)}
    if record["builder_revision"]:
        owners = _targets(hub, record)
    else:
        owners = [inventory.get(key, {"id": key, "repository": None, "paths": []}) for key in record["targets"]]
    return change_models.preview(hub, record, owners, data, sorted(inventory))


def _approve(hub, record, request, context):
    from . import change_execution
    if record["approval"]:
        with hub.db:
            _finish(hub, request["id"], record)
        return
    if not record["criteria"] or not record["targets"] or not record["markdown"].strip():
        raise ValueError("Approval requires requirements, at least one target, and testable acceptance criteria")
    if record["questions"]:
        raise ValueError("Resolve open questions before approval")
    _validate_graph(record)
    _restore(hub, change_id=record["id"])
    _targets(hub, record)
    path = _checkout(hub, record["project"])
    receipt = json.loads(request["details"])
    if not receipt:
        receipt = {"id": request["id"], "parent": repo.head(path)}
        _request_state(hub, request["id"], "approval", receipt)
    commit = repo.checkpoint(path, receipt, {record["path"]: _file(record)},
                             f"Approve {record['id']} revision {record['revision']}", automation_author=True)
    record["approval"] = {"commit": commit, "digest": record["digest"], "revision": record["revision"],
                          "at": time.time()}
    record["approval"]["request_context"] = context
    record["approval"]["execution"] = change_execution.prepare(hub, record)
    record.update(status="approved", updated=time.time())
    with hub.db:
        _store(hub, record)
        hub.db.execute("INSERT INTO change_approvals VALUES(?,?,?)", (record["id"], record["revision"], json.dumps(record)))
        _finish(hub, request["id"], record)


def _apply_draft(hub, request, old, data, proposal=None, imported_file=None):
    draft = _document(old, {**data, **(proposal or {})}, request["change_id"])
    conversation = data.get("creator_conversation", (old or {}).get("creator_conversation"))
    if conversation is not None:
        draft["creator_conversation"] = _conversation(conversation, saved=True)
    if draft["builder_revision"]:
        _, draft["builder_digest"] = _builder_input(hub, draft["builder_revision"])
        _targets(hub, draft)
        draft["digest"] = digest({k: draft[k] for k in CONTENT})
    if request["state"] == "proposed":
        details = json.loads(request["details"])
        if details.get("author_request"):
            draft["creator_conversation"] = [*draft.get("creator_conversation", [])[-59:],
                                             {"role": "user", "text": details["author_request"]}]
        draft["turns"] = [*draft["turns"], {"revision": draft["revision"], "provider": details["provider"],
                                           "model": details["model"], "status": "saved", "at": time.time()}]
    path = _checkout(hub, draft["project"])
    expected = _file(old) if old else None
    if imported_file is not None and repo.read(path, draft["path"]) == imported_file:
        expected = imported_file
    repo.write(path, draft["path"], _file(draft), expected)
    with hub.db:
        _store(hub, draft)
        _finish(hub, request["id"], draft)
    return get(hub, draft["id"])


def _validate_proposal(proposal, old, context, change_id):
    planned = builder_skills.apply_proposal(proposal, old)
    if planned:
        proposal["targets"] = [*_strings(proposal.get("targets", []), "targets"), *planned]
    if "targets" in proposal:
        proposed = _strings(proposal["targets"], "targets")
        known = set(json.loads(context["messages"][1]["content"])["available_targets"]) | set(old["targets"])
        unregistered = set(proposed) - known - planned.keys()
        if unregistered:
            raise ValueError("The model proposed an unregistered component in targets: " + ", ".join(sorted(unregistered)))
        prior_builds = builder_skills.contracts(builder_skills.read(old["markdown"]))
        retained = [target for target in old["targets"] if target not in prior_builds or target in planned]
        proposal["targets"] = list(dict.fromkeys([*retained, *proposed]))
    _document(old, proposal, change_id)


def _conversation(history, *, saved=False):
    if not isinstance(history, list) or len(history) > (256 if saved else 60) or any(
        not isinstance(m, dict) or m.get("role") not in ("user", "assistant") or
        not isinstance(m.get("text"), str) or len(m["text"]) > 16000 for m in history
    ) or sum(len(m["text"]) for m in history) > (500000 if saved else 75000):
        raise ValueError("Conversation exceeds the supported context. Start a new discussion from the saved spec.")
    return [{"role": m["role"], "text": m["text"]} for m in history]


def studio(hub, data, *, preview=False, review=False, infer=None):
    """Discuss or propose requirements without creating a project, saving a revision or dispatching work."""
    mode = data.get("mode")
    if mode not in (("draft",) if review else ("discuss", "draft")):
        raise ValueError("Choose discussion or draft")
    source = None
    if data.get("id"):
        record = _read(hub, data["id"], data.get("base_revision"))
        _base(record, data)
    else:
        seed = {k: data[k] for k in ("title", "project", "targets", "builder_revision") if k in data}
        seed.setdefault("title", "New idea")
        if data.get("library"):
            source = library_document(hub, data["library"])
            seed.update(project=source["project"], title=source["title"], markdown=source["markdown"])
        if seed.get("builder_revision"):
            row, request = build_specs._load(hub, seed["builder_revision"])
            if review:
                _, seed["builder_digest"] = _builder_input(hub, seed["builder_revision"])
            seed.update(title=request["spec"]["name"], markdown=request["spec"]["markdown"],
                        targets=[row["kind"] + "/" + row["target"]], criteria=request["spec"]["acceptance"])
        record = _document(None, seed, "new")
        record.update(project=seed.get("project"), revision=0)
    history = _conversation(data.get("messages", []))
    components = ownership.components(hub)
    tools = hub.rows("SELECT t.id,t.active AS version,json_extract(v.body,'$.spec.purpose') AS purpose "
                     "FROM tools t JOIN versions v ON v.tool=t.id AND v.v=t.active "
                     "WHERE t.id NOT IN ('service-builder','tool-builder') ORDER BY t.id")
    guidance = ("You are KI, the agent in Specs chat. Treat the conversation and catalogue as context. "
                "For a loose idea, ask what outcome matters before proposing a feature list. A suggestion only becomes "
                "scope when the operator accepts it. Surface consequential assumptions as open questions. "
                "If a component contract needs unconfirmed inputs or permissions, leave it out of builds and ask. "
                "Explore the intended user, outcome, first version, boundaries and a concrete acceptance example. "
                "Use published tools for reuse and registered source owners for edits. A project may be chosen later. "
                "Guide the operator from discussion to a proposed spec, then save, approval, checks and delivery. "
                "To start execution, the operator sends /queue in Specs chat and confirms the saved revision. ")
    instructions = guidance + (
        "Reply conversationally to the latest message and ask one high-value question if scope is unclear. "
        'Return JSON {"reply":"message to the operator"}.'
        if mode == "discuss" else draft_contracts.REQUIREMENTS if review else change_models.INSTRUCTIONS)
    extra = {"conversation": history,
             "published_tools": tools,
             "component_workflows": [{k: c[k] for k in ("id", "repository", "workflow")} for c in components]}
    if record["project"] and record["project"] != "ki":
        project = creator.load(hub, record["project"])
        brief = project.get("brief") or {}
        extra["owning_project"] = {"id": project["id"], "title": project["title"],
                                   "brief": (brief.get("markdown") or "")[:8000]}
    if source:
        extra["source_document"] = {k: source[k] for k in ("id", "title", "project", "path", "revision") if k in source}
    if data.get("proposal") is not None:
        proposed = data["proposal"]
        if not isinstance(proposed, dict):
            raise ValueError("Invalid proposed revision")
        draft = _document(record, proposed, record["id"])
        extra["unsaved_proposal"] = {k: draft[k] for k in ("title", "markdown", "targets", "criteria", "decisions", "questions", "dependencies")}
    owners = [c for c in components if c["id"] in record["targets"]]
    context = change_models.preview(hub, record, owners, data, sorted(c["id"] for c in components),
                                    instructions=instructions, extra=extra)
    if preview:
        return context
    base = {**record, **extra.get("unsaved_proposal", {})}
    if review:
        known_contracts = builder_skills.contracts(builder_skills.read(base["markdown"]))

        def check_revision():
            if data.get("id"):
                _base(_read(hub, record["id"]), data)

        def validate(raw):
            proposal = change_models.proposal_fields(raw)
            if "builds" in proposal:
                builds = builder_skills.contracts(proposal["builds"])
                proposal["builds"] = list({**known_contracts, **builds}.values())
            elif proposal.get("questions"):
                # A valid partial draft can mention intended targets before they have contracts.
                proposal["targets"] = [target for target in _strings(proposal.get("targets", []), "targets")
                                       if target not in draft_contracts.intents(raw)]
            _validate_proposal(proposal, base, context, record["id"])
            document = _document(base, proposal, record["id"])
            _validate_graph(document)
            _targets(hub, document)
            if not document["questions"] and not all((document["criteria"], document["targets"])):
                raise ValueError("Specify target components and testable acceptance criteria, or ask the operator about unresolved scope")
            return {k: document[k] for k in ("markdown", "criteria", "questions", "decisions", "targets", "dependencies")}

        structured_infer = None
        if context["provider"] == "local" and infer is None and hasattr(hub, "spec_review_infer"):
            profile = creator_models.profile(hub, "spec")
            def infer(messages):
                return hub.spec_review_infer(messages, context["model"], profile)
            def structured_infer(messages, schema, think):
                return hub.spec_review_infer(messages, context["model"], profile, schema=schema, think=think)
        return draft_reviews.start(hub, _key(data.get("request_id")), digest(data), context,
                                   validate, check_revision, infer, structured_infer)
    if context["provider"] == "openai" and context["preview_digest"] != data.get("preview_digest"):
        raise repo.Conflict("Review the exact OpenAI context before sending")
    if mode == "discuss":
        reply = change_models.response(hub, context, infer).get("reply")
        if not isinstance(reply, str) or not reply.strip() or len(reply) > 16000:
            raise ValueError("Creator returned an incomplete discussion reply")
        return {"reply": reply.strip()}
    proposal = change_models.generate(hub, context, infer)
    _validate_proposal(proposal, base, context, record["id"])
    return {k: proposal.get(k, base[k]) for k in ("markdown", "criteria", "questions", "decisions", "targets", "dependencies")}


def _queue_review(hub, data):
    record = _read(hub, data.get("id"))
    _base(record, data)
    message = data.get("prompt")
    if not isinstance(message, str) or len(message) > 2000 or not re.fullmatch(r"/queue(?:\s+.+)?", message.strip(), re.S):
        raise ValueError("Send /queue in Specs chat to review a saved change")
    if record["approval"]:
        raise repo.Conflict("This revision already has execution approval")
    if record["questions"] or not all((record["markdown"].strip(), record["criteria"], record["targets"])):
        raise ValueError("Save requirements, targets and acceptance criteria, and resolve open questions first")
    _validate_graph(record)
    _targets(hub, record)
    # Preserve the initiating request and recent discussion within the build model's input budget.
    history = _conversation(data["messages"]) if "messages" in data else record.get("creator_conversation", [])
    initial = next((m for m in record.get("creator_conversation", []) if m["role"] == "user"), None)
    initial = initial or next((m for m in history if m["role"] == "user"), None)
    context = {"request": message.strip(), "initial_request": initial["text"][:2000] if initial else "",
               "discussion": [{"role": m["role"], "text": m["text"][:1000]} for m in history[-4:]]}
    token = uuid.uuid4().hex
    with hub.db:
        hub.db.execute("DELETE FROM change_queue_reviews WHERE created < ?", (time.time() - 86400,))
        hub.db.execute("INSERT INTO change_queue_reviews VALUES(?,?,?,?,?,?)",
                       (token, record["id"], record["revision"], record["digest"], json.dumps(context), time.time()))
    return {**{k: record[k] for k in ("id", "revision", "title", "targets", "criteria", "digest")},
            "queue_token": token, "context": context}


def act(hub, action, data, *, infer=None):
    """All clients use the same revision review and confirmation protocol."""
    initialize(hub)
    if action in ("approve", "retry"):
        raise ValueError("Request execution in Specs chat")
    if action == "queue-review":
        with hub.lock:
            return _queue_review(hub, data)
    if action == "chat-retry":
        from . import change_execution
        with hub.lock:
            record = get(hub, data.get("id"))
            _base(record, data)
            prompt = data.get("prompt", "")
            if not isinstance(prompt, str) or not prompt.startswith("/retry "):
                raise ValueError("Send /retry followed by the blocked repository in Specs chat")
            return change_execution.review(hub, record, "retry", {**data, "repository": prompt[7:].strip()})
    if action == "studio-review-start":
        return studio(hub, data, review=True, infer=infer)
    if action == "studio-review-status":
        return draft_reviews.status(hub, _key(data.get("request_id")))
    if action == "studio-review-cancel":
        return draft_reviews.cancel(hub, _key(data.get("request_id")))
    if action == "studio-review-confirm":
        return draft_reviews.confirm(hub, _key(data.get("request_id")), data.get("preview_digest"))
    if action in ("studio-preview", "studio-turn"):
        return studio(hub, data, preview=action == "studio-preview", infer=infer)
    if action == "settings":
        return change_models.configure(hub, data)
    if action == "preview":
        record = _read(hub, data.get("id"))
        _base(record, data)
        return _preview(hub, record, data)
    if action not in ("create", "import", "save", "turn", "queue-from-chat"):
        raise ValueError("Unknown change-spec action")
    imported_file = None
    if action == "import":
        reviewed = data
        data = _import_data(reviewed)
        if data is not reviewed:
            imported_file = reviewed["markdown"].encode()
    key = _key(data.get("request_id"))
    fingerprint = digest([action, data])
    creating = action == "create" or (action == "import" and not data.get("id"))
    if action == "create" and data.get("id"):
        raise ValueError("KI assigns a stable ID when creating a change")
    change_id = ("chg-" + uuid.uuid5(uuid.NAMESPACE_URL, "ki-change:" + key).hex) if creating else data.get("id")
    if not isinstance(change_id, str) or not re.fullmatch(r"chg-[0-9a-f]{32}", change_id):
        raise ValueError("Choose a valid change spec")
    with hub.lock:
        request = _request(hub, key)
        if request:
            if request["fingerprint"] != fingerprint:
                raise repo.Conflict("This request ID was already used with different input")
            if request["state"] == "done":
                return get(hub, change_id, request["revision"])
            if request["state"] in ("generating", "failed"):
                details = json.loads(request["details"])
                if request["state"] == "generating" and details.get("process") == PROCESS:
                    raise ConcurrentTurn("This model request is already in progress")
                raise repo.Conflict("The model request was interrupted. Review the current draft and start a new turn.")
        else:
            with hub.db:
                hub.db.execute("INSERT INTO change_requests VALUES(?,?,?,'pending','{}',NULL)",
                               (key, fingerprint, change_id))
            request = _request(hub, key)
        old = None if creating else _read(hub, change_id)
        if old:
            _base(old, data)
        if action == "queue-from-chat":
            rows = hub.rows("""SELECT context FROM change_queue_reviews WHERE token=? AND change_id=?
                               AND revision=? AND digest=? AND created>=?""",
                            (data.get("queue_token"), old["id"], old["revision"], old["digest"], time.time() - 86400))
            if not rows:
                raise repo.Conflict("Review this saved revision again in Specs chat")
            context = json.loads(rows[0]["context"])
            if old["approval"] and old["approval"].get("request_context") != context:
                raise repo.Conflict("This revision already has a different approved request")
            _approve(hub, old, request, context)
            return get(hub, change_id)
        if action != "turn":
            return _apply_draft(hub, request, old, data, imported_file=imported_file)
        if request["state"] == "proposed":
            return _apply_draft(hub, request, old, {}, json.loads(request["details"])["proposal"])
        context = _preview(hub, old, data)
        if context["provider"] == "openai" and context["preview_digest"] != data.get("preview_digest"):
            raise repo.Conflict("Review the exact OpenAI context before sending this turn")
        _request_state(hub, key, "generating", {"process": PROCESS})
    try:
        proposal = change_models.generate(hub, context, infer)
        _validate_proposal(proposal, old, context, change_id)
    except Exception:
        with hub.lock:
            _request_state(hub, key, "failed", {})
        raise
    with hub.lock:
        details = {"provider": context["provider"], "model": context["model"], "proposal": proposal,
                   "base_revision": old["revision"], "author_request": data["prompt"]}
        _request_state(hub, key, "proposed", details)
        current = _read(hub, change_id)
        _base(current, data)
        return _apply_draft(hub, _request(hub, key), current, {}, proposal)
