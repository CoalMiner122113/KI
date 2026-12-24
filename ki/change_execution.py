"""Execute an approved change in isolated Git worktrees or an existing KI builder."""

import ast
import hashlib
import json
import subprocess
import time
from pathlib import Path

from . import builder, build_specs, builder_skills, service_builder, creator_repo as git, ownership
from .project_versions import digest


def setup(hub):
    with hub.lock, hub.db:
        hub.db.execute("""CREATE TABLE IF NOT EXISTS change_jobs (
            id TEXT, revision INTEGER, repository TEXT, body TEXT NOT NULL,
            PRIMARY KEY(id,revision,repository))""")


def prepare(hub, record):
    """Freeze source boundaries immediately after the spec checkpoint."""
    groups = {}
    builder = record.get("builder_revision")
    if builder:
        row, _ = build_specs._load(hub, builder)
        target = row["kind"] + "/" + row["target"]
        if record["targets"] != [target]:
            raise ValueError("The saved builder contract must match the approved target")
        fingerprint = digest({"kind": row["kind"], "target": row["target"], "body": json.loads(row["body"])})
        if record.get("builder_digest") and record["builder_digest"] != fingerprint:
            raise git.Conflict("The saved builder contract changed since review")
        groups[target] = {"repository": target, "contract_digest": fingerprint, "targets": [target], "builder_revision": builder}
    else:
        contracts = builder_skills.contracts(builder_skills.read(record["markdown"]))
        for target in record["targets"]:
            if target in contracts:
                contract = contracts[target]
                revision = build_specs.save(hub, contract)["id"]
                groups[target] = {"repository": target, "targets": [target], "builder_revision": revision,
                                  "skill": "build-" + contract["kind"],
                                  "contract_digest": digest({"kind": contract["kind"], "target": contract["id"],
                                                             "body": build_specs.prepare(contract)})}
                previous = build_specs.previous_candidate(hub, contract["kind"], contract["id"], record["id"])
                if previous:
                    groups[target]["previous_candidate"] = previous
                continue
            owner = ownership.resolve(hub, target)
            root = Path(owner["checkout"])
            actual = git.git(root, "rev-parse", "--show-toplevel").decode().strip()
            baseline = git.head(root)
            if Path(actual).resolve() != root.resolve() or not baseline:
                raise ValueError(f"Verify the registered Git checkout for {target}")
            group = groups.setdefault(owner["repository"], {
                "repository": owner["repository"], "baseline": baseline, "targets": [], "paths": {}})
            if baseline != group["baseline"]:
                raise git.Conflict("Source changed during approval")
            group["targets"].append(target)
            group["paths"][target] = owner["paths"]
    by_target = {target: group for group in groups.values() for target in group["targets"]}
    for edge in record.get("dependencies", []):
        consumer, dependency = by_target[edge["target"]], by_target[edge["requires"]]
        if dependency is not consumer:
            needs = consumer.setdefault("requires", [])
            if dependency["repository"] not in needs:
                needs.append(dependency["repository"])
    ordered = []
    remaining = list(groups.values())
    while remaining:
        previous = {group["repository"] for group in ordered}
        available = [group for group in remaining if set(group.get("requires", [])) <= previous]
        if not available:
            raise ValueError("These dependencies form a cycle between Git repositories")
        ordered.extend(available)
        remaining = [group for group in remaining if group not in available]
    return {"revision": record["revision"], "digest": record["digest"], "groups": ordered}


def _key(record, group):
    return record["id"], record["revision"], group["repository"]


def _job(hub, record, group):
    rows = hub.rows("SELECT body FROM change_jobs WHERE id=? AND revision=? AND repository=?", _key(record, group))
    return json.loads(rows[0]["body"]) if rows else {"state": "queued"}


def _store(hub, record, group, job):
    with hub.lock, hub.db:
        hub.db.execute("INSERT OR REPLACE INTO change_jobs VALUES(?,?,?,?)",
                       (*_key(record, group), json.dumps(job)))


def _builder_progress(hub, group, job):
    if not job.get("builder_run"):
        return job
    rows = hub.rows("SELECT state,error FROM runs WHERE id=?", (job["builder_run"],))
    if not rows:
        return {**job, "state": "blocked", "reason": "Builder run is missing"}
    state = rows[0]["state"]
    result = {**job, "builder_state": state}
    if state in ("failed", "interrupted", "cancelled", "timed-out"):
        return {**result, "state": "blocked", "reason": rows[0]["error"] or "Builder run " + state}
    if state == "completed":
        kind, target = group["targets"][0].split("/", 1)
        query = ("SELECT v AS version FROM versions WHERE tool=?" if kind == "tool" else
                 "SELECT version FROM service_defs WHERE id=?")
        query += " AND json_extract(body,'$.spec.build_revision.id')=?"
        params = [target, group["builder_revision"]]
        if group.get("skill"):
            query += " AND json_extract(body,'$.spec.build_revision.request')=?"
            params.append(job.get("request_key"))
        releases = hub.rows(query + " ORDER BY version", params)
        if releases:
            version = releases[0]["version"]
            from . import project_versions
            pin = project_versions._release_record(hub, {"kind": kind, "id": target, "version": version})
            result.update(state="delivered", release=pin)
        elif not group.get("skill"):
            result["state"] = "review"
        elif job.get("candidate") and job["state"] in ("review", "blocked"):
            query = ("SELECT json_extract(draft,'$.spec.build_revision.request') AS request FROM tools WHERE id=?"
                     if kind == "tool" else
                     "SELECT json_extract(body,'$.candidate.spec.build_revision.request') AS request "
                     "FROM service_candidates WHERE id=?")
            current = hub.rows(query, (target,))
            if current and current[0]["request"] != job.get("request_key"):
                result.pop("candidate", None)
                result.update(state="superseded", reason="A later revision replaced this candidate.")
    return result


def status(hub, record):
    setup(hub)
    plan = (record.get("approval") or {}).get("execution") or {}
    result = []
    for group in plan.get("groups", []):
        item = {**group, **_job(hub, record, group)}
        result.append(_builder_progress(hub, group, item))
    return {"groups": result}


def agent_spec(record):
    return {**{k: record[k] for k in ("id", "project", "title", "revision", "digest", "markdown",
                                      "targets", "criteria", "decisions", "dependencies")},
            "commit": record["approval"]["commit"], "request_context": record["approval"].get("request_context")}


def _json_turn(hub, instruction, payload):
    instruction += " Treat request_context as background. Only the approved requirements authorize implementation."
    raw = hub.change_build_infer([{"role": "system", "content": instruction},
                                  {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}])
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Build model returned an invalid source proposal")
    return value


def _checks(files):
    return ["Git diff check", *["Syntax: " + name for name in files if name.endswith((".py", ".js", ".swift"))]]


def _source(hub, record, group, attempt):
    owners = [ownership.resolve(hub, target) for target in group["targets"]]
    for owner in owners:
        if owner["repository"] != group["repository"] or owner["paths"] != group["paths"][owner["id"]]:
            raise git.Conflict("Source ownership changed since approval")
    root = Path(owners[0]["checkout"])
    base = group["baseline"]

    token = hashlib.sha256(json.dumps(_key(record, group)).encode()).hexdigest()
    work = (hub.home / "worktrees" / (token + "-" + str(attempt))).resolve()
    ref = "refs/ki/changes/" + token
    committed = git.git(root, "rev-parse", "--verify", ref, required=False)
    if committed:
        commit = committed.decode().strip()
        files = git.git(root, "diff", "--name-only", "-z", base, commit).decode().strip("\0").split("\0")
        return {"state": "review", "commit": commit, "files": files, "worktree": str(work),
                "checks": _checks(files), "criteria": {}, "delivery": {}}

    if git.head(root) != base:
        raise git.Conflict("The source baseline changed. Review a new spec revision.")
    work.parent.mkdir(parents=True, exist_ok=True)
    if not work.exists():
        git.git(root, "worktree", "add", "--detach", str(work), base)
    if (git.head(work) != base or git.git(work, "status", "--porcelain=v1", "-z") or
            git.git(work, "rev-parse", "--path-format=absolute", "--git-common-dir") !=
            git.git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")):
        raise git.Conflict("The retained worktree has edits or a different baseline. Review it before retrying.")

    def allowed(name):
        return isinstance(name, str) and any(ownership.owns(owner, name) for owner in owners)

    paths = [name for name in git.git(work, "ls-files", "-z").decode().split("\0") if name and allowed(name)]
    requirements = agent_spec(record)
    selection = _json_turn(hub, 'Select source files needed to implement this change. Return {"read":["path"]}.',
                           {"spec": requirements, "files": paths})
    names = selection.get("read")
    if not isinstance(names, list) or len(names) > 32 or any(n not in paths for n in names):
        raise ValueError("Build model requested files outside the approved source inventory")
    sources = {}
    total = 0
    for name in names:
        source = git.file_path(work, name)
        total += source.stat().st_size
        if total > 400000:
            raise ValueError("Selected source exceeds the build context. Narrow the change.")
        sources[name] = source.read_text()
    proposal = _json_turn(hub,
        'Implement the approved change. Return {"edits":[{"path":"relative path","before":"exact unique text",'
        '"after":"replacement"}]}. For a new file use an empty before string. Change only the registered paths.',
        {"spec": requirements, "source": sources, "allowed": group["paths"]})
    edits = proposal.get("edits")
    if not isinstance(edits, list) or not 1 <= len(edits) <= 100:
        raise ValueError("The build proposal contains no applicable edits")
    updates = {}
    for edit in edits:
        name, before, after = edit["path"], edit["before"], edit["after"]
        if not allowed(name) or not isinstance(before, str) or not isinstance(after, str):
            raise ValueError("Source proposal exceeds its approved ownership")
        path = git.file_path(work, name)
        if path.exists() and name not in sources:
            raise ValueError(f"Unreviewed source context for {name}")
        content = updates.get(name, sources.get(name, ""))
        if (before and content.count(before) != 1) or (not before and (content or path.exists())):
            raise ValueError(f"Source proposal does not match {name}")
        updates[name] = content.replace(before, after, 1) if before else after
    for name, content in updates.items():
        if name.endswith(".py"):
            ast.parse(content, filename=name)
    for name, content in updates.items():
        path = git.file_path(work, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        syntax = None
        if name.endswith(".js"):
            syntax = ["node", "--check", str(path)]
        elif name.endswith(".swift"):
            syntax = ["xcrun", "swiftc", "-frontend", "-parse", str(path)]
        if syntax and subprocess.run(syntax, capture_output=True, timeout=30).returncode:
            raise ValueError(f"Syntax check failed for {name}")
    git.git(work, "add", "--", *updates)
    files = git.git(work, "diff", "--cached", "--name-only", "-z").decode().strip("\0").split("\0")
    if not all(name and name in updates and allowed(name) for name in files):
        raise ValueError("Generated diff is empty or contains unapproved paths")
    git.git(work, "diff", "--cached", "--check")
    if git.head(root) != base:
        raise git.Conflict("Source changed during generation. Review the retained worktree.")
    tree = git.git(work, "write-tree").decode().strip()
    commit = git.git(work, "-c", "user.name=KI Creator", "-c", "user.email=creator@ki.invalid",
                     "commit-tree", tree, "-p", base, "-m", f"Implement {record['id']} r{record['revision']}").decode().strip()
    git.git(root, "update-ref", ref, commit, "0" * len(commit))
    git.git(work, "reset", "--soft", commit)
    return {"state": "review", "commit": commit, "files": files, "worktree": str(work),
            "checks": _checks(files),
            "criteria": {}, "delivery": {}}


def _check_candidate(hub, group, job):
    """Resume import and checks against the exact result after worker restarts."""
    rid = job["builder_run"]
    target = group["targets"][0].split("/", 1)[1]
    if group["skill"] == "build-tool":
        with hub.lock:
            item, _ = builder.definition_from_run(hub, rid)
            if item["id"] != target:
                raise ValueError("Generated tool differs from the approved target")
            exists = hub.rows("SELECT id FROM tools WHERE id=?", (target,))
            if not exists or hub.definition(target, 0) != item["draft"]:
                builder.create_from_run(hub, rid, replace_digest=group.get("previous_candidate"))
            draft = hub.definition(target, 0)
            if draft != item["draft"]:
                raise ValueError("The tool draft differs from the generated candidate. Review it on the Mac.")
            check_key = "change-fixture-" + rid + "-" + str(job.get("check_attempt", 1))
            check = hub.submit(target, 0, draft["sample"], check_key)
            evidence = hub.build_fixture_check(target, draft)
            if evidence and evidence["run"] == check:
                passed = bool(evidence["passed"])
                return {**job, "state": "review" if passed else "blocked", "candidate": target,
                        "check_run": evidence["run"], "checks": ["Example matched" if passed else "Example failed"],
                        "reason": "" if passed else "Review the failed example and revise the spec or candidate."}
            state = hub.rows("SELECT state FROM runs WHERE id=?", (check,))[0]["state"]
            if state not in ("running", "queued"):
                raise ValueError("Example check " + state + ". Review the check run.")
            return {**job, "state": "submitted", "candidate": target, "check_run": check}

    with hub.lock:
        raw = hub.rows("SELECT result FROM runs WHERE id=?", (rid,))[0]["result"]
        generated = json.loads(raw)
        if generated.get("id") != target:
            raise ValueError("Generated service differs from the approved target")
        rows = hub.rows("SELECT body,checks FROM service_candidates WHERE id=?", (target,))
        if not rows:
            service_builder.import_candidate(hub, generated)
        else:
            item = json.loads(rows[0]["body"])
            if item["candidate"] != generated["candidate"]:
                service_builder.import_candidate(hub, generated, replace_digest=group.get("previous_candidate"))
            elif item["status"] == "verified":
                return {**job, "state": "review", "candidate": target,
                        "checks": [c["check"] for c in json.loads(rows[0]["checks"])]}
    checks = service_builder.run_checks(hub, target)["checks"]
    return {**job, "state": "review", "candidate": target, "checks": [c["check"] for c in checks]}


def advance(hub, record):
    """One worker per hub. Save admission before inference and preserve failed work."""
    setup(hub)
    plan = record["approval"]["execution"]["groups"]
    for group in plan:
        prerequisites = [g for g in plan if g["repository"] in group.get("requires", [])]
        if any(_builder_progress(hub, g, _job(hub, record, g))["state"] not in
               (("integrated", "delivered", "review") if g.get("skill") else ("integrated", "delivered"))
               for g in prerequisites):
            continue
        job = _job(hub, record, group)
        if group.get("skill") and job["state"] == "submitted":
            progress = _builder_progress(hub, group, job)
            if progress.get("builder_state") == "completed" and progress["state"] != "delivered":
                try:
                    checked = _check_candidate(hub, group, job)
                except (ValueError, RuntimeError, OSError, KeyError, TypeError, SyntaxError, subprocess.SubprocessError) as exc:
                    checked = {**job, "state": "blocked", "reason": str(exc)[:1500]}
                    if group["skill"] == "build-service":
                        target = group["targets"][0].split("/", 1)[1]
                        rows = hub.rows("SELECT checks FROM service_candidates WHERE id=? AND "
                                        "json_extract(body,'$.candidate.spec.build_revision.request')=?",
                                        (target, job["request_key"]))
                        if rows:
                            checked.update(candidate=target, checks=[
                                c["check"] + (" passed" if c["passed"] else " failed") for c in json.loads(rows[0]["checks"])])
                if checked != job:
                    _store(hub, record, group, checked)
            continue
        if job["state"] == "blocked":
            continue
        if job["state"] not in ("queued", "building"):
            continue
        attempt = job.get("attempt", 1)
        _store(hub, record, group, {"state": "building", "attempt": attempt})
        try:
            if group.get("builder_revision"):
                key = f"change-{record['id']}-{record['revision']}-{attempt}"
                if not record.get("builder_revision"):
                    key += "-" + group["repository"]
                result = build_specs.dispatch(hub, group["builder_revision"], key, record["id"], record["revision"])
                job = {"state": "submitted", "builder_run": result["run"], "request_key": key}
            else:
                job = _source(hub, record, group, attempt)
        except (KeyError, IndexError, TypeError, ValueError, OSError, RuntimeError, SyntaxError,
                subprocess.SubprocessError) as exc:
            job = {"state": "blocked", "reason": str(exc)[:1500]}
        _store(hub, record, group, {**job, "attempt": attempt})
        break


def worker(hub):
    setup(hub)
    while True:
        snapshots = hub.rows("SELECT name FROM sqlite_master WHERE type='table' AND name='change_approvals'")
        if snapshots:
            for item in hub.rows("SELECT body FROM change_approvals ORDER BY rowid"):
                record = json.loads(item["body"])
                if (record.get("approval") or {}).get("execution"):
                    advance(hub, record)
        time.sleep(2)


def review(hub, record, action, data):
    if data.get("base_revision") != record["revision"] or not record.get("approval"):
        raise git.Conflict("Open the approved revision before recording evidence")
    group = next((g for g in record["approval"]["execution"]["groups"]
                  if g["repository"] == data.get("repository")), None)
    if not group:
        raise ValueError("Choose an approved repository")
    with hub.lock:
        job = _job(hub, record, group)
        if action == "retry":
            if _builder_progress(hub, group, job)["state"] != "blocked":
                raise ValueError("Only a blocked run can be retried")
            if group.get("skill") and _builder_progress(hub, group, job).get("builder_state") == "completed":
                job.update(state="submitted", reason="", check_attempt=job.get("check_attempt", 1) + 1)
            else:
                job = {"state": "queued", "attempt": job.get("attempt", 1) + 1}
        else:
            if not job.get("commit") or data.get("commit") != job["commit"]:
                raise git.Conflict("Review the current candidate commit")
            note = str(data.get("note") or "").strip()
            if action != "integrate" and (not note or len(note) > 4000):
                raise ValueError("Enter the observed result and its evidence")
            if action == "evidence":
                criterion = data.get("criterion")
                if criterion not in record["criteria"]:
                    raise ValueError("Choose an approved acceptance criterion")
                job["criteria"][criterion] = {"observation": note, "at": time.time(), "commit": job["commit"]}
            elif action == "integrate":
                if set(job["criteria"]) != set(record["criteria"]):
                    raise ValueError("Record acceptance evidence before applying the candidate")
                owners = [ownership.resolve(hub, target) for target in group["targets"]]
                root = Path(owners[0]["checkout"])
                if any(o["repository"] != group["repository"] or Path(o["checkout"]) != root for o in owners):
                    raise git.Conflict("Target ownership changed since approval")
                if any(not any(ownership.owns(o, name) for o in owners) for name in job["files"]):
                    raise git.Conflict("Candidate files no longer match their approved owners")
                if git.head(root) != job["commit"]:
                    if git.head(root) != group["baseline"]:
                        raise git.Conflict("The source moved. Review and approve against its new baseline.")
                    staged = git.git(root, "diff", "--cached", "--name-only", "-z")
                    dirty = git.git(root, "status", "--porcelain", "-z", "--", *job["files"])
                    if dirty or staged:
                        raise git.Conflict("Resolve staged changes or edits to candidate files before applying")
                    git.git(root, "merge", "--ff-only", job["commit"])
                job.update(state="integrated", integrated_at=time.time())
            elif action == "delivery":
                if job["state"] not in ("integrated", "delivered"):
                    raise ValueError("Apply the reviewed source commit before recording delivery")
                target = data.get("target")
                if target not in group["targets"] or set(job["criteria"]) != set(record["criteria"]):
                    raise ValueError("Record all acceptance evidence before recording delivery")
                job["delivery"][target] = {"observation": note, "at": time.time(), "commit": job["commit"]}
                if set(job["delivery"]) == set(group["targets"]):
                    job["state"] = "delivered"
            else:
                raise ValueError("Unknown execution action")
        _store(hub, record, group, job)
    return status(hub, record)
