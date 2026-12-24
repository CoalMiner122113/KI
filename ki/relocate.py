"""Inventory, rehearse, relocate and roll back the KI Git workspace while the hub is offline."""

import argparse
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import sqlite3
import subprocess

from . import creator_repo, ownership
from .reconcile_projects import Registry


def _git(path, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    result = subprocess.run(["git", "-C", str(path), *args], env=env, capture_output=True, check=True)
    return result.stdout


def _snapshot(path):
    if path.is_symlink() or path != path.resolve() or (path / ".git").is_symlink():
        raise ValueError(f"Inspect redirected repository {path}")
    if not (path / ".git").is_dir():
        raise ValueError(f"Expected an independent Git checkout at {path}")
    if Path(_git(path, "rev-parse", "--show-toplevel").decode().strip()) != path:
        raise ValueError(f"Invalid Git root at {path}")
    worktrees = [x[9:] for x in _git(path, "worktree", "list", "--porcelain", "-z").decode().split("\0")
                 if x.startswith("worktree ")]
    status = _git(path, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    return {"head": creator_repo.head(path), "branches": _git(path, "branch", "--format=%(refname:short)").decode().splitlines(),
            "remotes": _git(path, "remote").decode().splitlines(), "worktrees": worktrees,
            "refs_sha256": hashlib.sha256(_git(path, "for-each-ref", "--format=%(refname) %(objectname)")).hexdigest(),
            "working_changes": len([x for x in status.split(b"\0") if x]),
            "status_sha256": hashlib.sha256(status).hexdigest()}


def process_bindings(moves):
    """Return process labels using a checkout. Keep arguments and open-file names private."""
    if not moves:
        return []
    sources = [move["source"] for move in moves]
    found = {}
    paused = set()
    ps = subprocess.run(["/bin/ps", "-axo", "pid=,state=,command="], capture_output=True, check=True)
    for line in ps.stdout.decode(errors="replace").splitlines():
        fields = line.strip().split(None, 2)
        if len(fields) == 3:
            pid, state, command = int(fields[0]), fields[1], fields[2]
            if state.startswith("T"):
                paused.add(pid)
            if pid != os.getpid() and any(source in command for source in sources):
                found[pid] = {"pid": pid, "name": Path(command.split()[0]).name, "uses": "command argument"}
    files = subprocess.run(["/usr/sbin/lsof", "-nP", "-u", str(os.getuid()), "-Fpcfan"],
                           capture_output=True, timeout=60)
    if files.returncode and not files.stdout:
        raise ValueError("Inspect active checkout users with lsof before relocating")
    pid, name, fd, access = 0, "", "", ""
    for line in files.stdout.decode(errors="replace").splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("c"):
            name = line[1:]
        elif line.startswith("f"):
            fd, access = line[1:], ""
        elif line.startswith("a"):
            access = line[1:]
        elif (line.startswith("n/") and pid not in (os.getpid(), 0) and name != "lsof"
              and (fd in ("cwd", "txt") or access in ("w", "u"))):
            # A suspended process cannot write. Its cwd retains the same inode
            # across rename. Keep checking its executable, arguments and write handles.
            if fd == "cwd" and pid in paused and access not in ("w", "u"):
                continue
            if any(line[1:] == path or line[1:].startswith(path + "/") for path in sources):
                found[pid] = {"pid": pid, "name": name, "uses": "open file or working directory"}
    return sorted(found.values(), key=lambda record: record["pid"])


def live_home(home):
    return Path(home) == Path.home() / "Library/Application Support/KI"


def inventory(db, platform, root, home, agents=None):
    """Read live records without constructing a Hub (which performs job recovery)."""
    platform, root, home = Path(platform).resolve(), Path(root).resolve(), Path(home).resolve()
    hub = Registry(db)
    hub.source_checkout = platform
    owners, issues = {}, []

    def add(path, identity):
        path = Path(path)
        if str(identity) != str(Path(identity)) or not ownership._relative(identity):
            issues.append(f"Invalid repository ID {identity}")
        elif path in owners and owners[path] != identity:
            issues.append(f"Conflicting owners {owners[path]} and {identity} at {path}")
        else:
            owners[path] = identity

    add(platform, "platform/ki")
    for row in hub.rows("SELECT id,body FROM creator_projects"):
        project = json.loads(row["body"])
        if project.get("repo"):
            add(project["repo"], "projects/" + row["id"])
        if project.get("job") or project.get("repo_pending") or ((project.get("solution") or {}).get("run") or {}).get("status") == "running":
            issues.append("Finish active work in project " + row["id"])
    for item in ownership.components(hub):
        if item.get("issue"):
            issues.append(item["issue"])
        if not item["checkout"]:
            continue
        path = Path(item["checkout"])
        if path not in owners:
            add(path, item["repository"])
    # Public releases can retain historical paths. Only live registrations are rebound.
    registration = home / "learning-service.json"
    if registration.exists():
        path = Path(json.loads(registration.read_text())["source"])
        if path not in owners:
            add(path, "services/ki-learning")
    roots = [Path(hub.config("creator_project_root", str(Path.home() / "Developer/KI Projects"))), root]
    for collection in roots:
        if collection.is_dir():
            for folder in [collection, *(collection / name for name in
                                        ("Artifacts/tools", "Artifacts/services", "platform", "services", "tools", "apps", "projects"))]:
                if folder.is_dir():
                    for child in folder.iterdir():
                        if (child / ".git").exists() and child not in owners:
                            issues.append(f"Unregistered Git checkout {child}")
    moves = []
    for source, repository in sorted(owners.items(), key=lambda pair: -len(pair[0].parts)):
        dest = root / repository
        if dest == source:
            continue
        try:
            snapshot = _snapshot(source)
            if len(snapshot["worktrees"]) > 1:
                issues.append(f"Relocate linked Git worktrees together for {source}")
            if dest.exists() or dest.is_symlink() or dest != dest.resolve():
                issues.append(f"Destination already exists or is redirected: {dest}")
            if dest.is_relative_to(source):
                issues.append(f"Destination is inside source checkout {source}")
            if any(m["destination"] == str(dest) for m in moves):
                issues.append(f"Multiple source checkouts map to {dest}")
            moves.append(dict(repository=repository, source=str(source), destination=str(dest), **snapshot))
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            issues.append(str(error))
    consumers = [str(registration)] if registration.exists() else []
    if agents:
        consumers.extend(str(file) for file in sorted(Path(agents).glob("local.ki.*.plist")))
    processes = None
    if live_home(home):
        try:
            processes = process_bindings(moves)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return {"version": 1, "processes": processes, "workspace": str(root), "platform": str(platform), "runtime": str(home),
            "moves": moves, "path_consumers": consumers, "issues": issues}


def _walk_digest(path, exclude=()):
    digest = hashlib.sha256()
    def visit(folder):
        for entry in sorted(folder.iterdir()):
            if entry in exclude:
                continue
            st = entry.lstat()
            digest.update(os.fsencode(entry.relative_to(path)) + b"\0" + str(st.st_mode).encode() + b"\0")
            if entry.is_symlink():
                value = os.fsencode(os.readlink(entry))
            elif entry.is_dir():
                visit(entry)
                continue
            elif entry.is_file():
                with entry.open("rb") as stream:
                    value = hashlib.file_digest(stream, "sha256").digest() if hasattr(hashlib, "file_digest") else _file_digest(stream)
            else:
                raise ValueError(f"Checkout contains special file {entry}. Stop its writer before relocation.")
            digest.update(hashlib.sha256(value).digest())
    visit(path)
    return digest.hexdigest()


def _file_digest(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        digest.update(chunk)
    return digest.digest()


def _write(path, data):
    temporary = path.with_name(path.name + ".pending")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def rehearse(plan, recovery):
    """Create a recoverable copy of every checkout, including ignored and local-only files."""
    if plan["issues"]:
        raise ValueError("\n".join(plan["issues"]))
    recovery = Path(recovery).resolve()
    for move in plan["moves"]:
        for value in (move["source"], move["destination"]):
            if recovery.is_relative_to(Path(value)):
                raise ValueError("Keep recovery copies outside the source and destination checkouts")
    # Save binding expectations at rehearsal time as well as source contents.
    with closing(sqlite3.connect((Path(plan["runtime"]) / "ki.db").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        edits = _patches(db, plan)
    recovery.mkdir(mode=0o700, parents=True, exist_ok=False)
    _write(recovery / "bindings.json", json.dumps(edits).encode())
    for index, name in enumerate(plan["path_consumers"]):
        shutil.copy2(name, recovery / f"binding-{index}")

    for index, move in enumerate(plan["moves"]):
        src = Path(move["source"])
        nested = {Path(m["source"]) for m in plan["moves"] if Path(m["source"]).is_relative_to(src) and m is not move}
        def ignore(parent, names):
            return [name for name in names if Path(parent) / name in nested]
        copy = recovery / f"repository-{index}"
        shutil.copytree(src, copy, symlinks=True, ignore=ignore)
        move["sha256"] = _walk_digest(src, nested)
        if _walk_digest(copy) != move["sha256"]:
            raise ValueError(f"Recovery copy differs for {src}")
        _git(copy, "fsck", "--connectivity-only")
    _write(recovery / "plan.json", (json.dumps(plan, indent=2) + "\n").encode())
    return recovery


def _redirect(value, moves):
    if isinstance(value, dict):
        return {k: _redirect(v, moves) for k, v in value.items()}
    if isinstance(value, list):
        return [_redirect(v, moves) for v in value]
    if isinstance(value, str) and value.startswith("/"):
        for old, new in moves:
            if value == old or value.startswith(old + "/"):
                return new + value[len(old):]
    return value


@contextmanager
def _offline(home):
    with (home / "hub.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Stop the KI hub before changing checkout bindings") from None
        yield


def _patches(db, plan):
    moves = [(m["source"], m["destination"]) for m in plan["moves"]]
    edits = []
    def edit(table, key, old, new):
        if old != new:
            edits.append([table, key, old, new])
    for row in db.execute("SELECT id, body FROM creator_projects"):
        body = json.loads(row["body"])
        body["repo"] = _redirect(body.get("repo"), moves)
        for spec in body.get("specs", {}).values():
            ref = spec.get("refinement")
            if ref:
                ref["repo"] = _redirect(ref["repo"], moves)
        if body != json.loads(row["body"]):
            edit("project", [row["id"]], row["body"], json.dumps(body))
    for row in db.execute("SELECT kind,id,checkout FROM creator_artifacts"):
        edit("artifact", [row["kind"], row["id"]], row["checkout"], _redirect(row["checkout"], moves))
    for row in db.execute("SELECT id,body FROM creator_ios_apps"):
        body = json.loads(row["body"])
        current = body.get("source_checkout") or body["draft"]["repo"]
        new = _redirect(current, moves)
        if new != current:
            # The path is part of the reviewed digest. Rebind only the execution location.
            body["source_checkout"] = new
            edit("ios", [row["id"]], row["body"], json.dumps(body))
    config = dict(db.execute("SELECT k,v FROM config"))
    aliases = json.loads(config.get("checkout_aliases", "{}"))
    for key, val in (("checkout_aliases", {**aliases, **dict(moves)}), ("workspace_root", plan["workspace"]),
                     ("creator_project_root", str(Path(plan["workspace"]) / "projects"))):
        edit("config", [key], config.get(key), json.dumps(val))
    return edits


FIELDS = {"project": ("creator_projects", "body", "id=?"), "ios": ("creator_ios_apps", "body", "id=?"),
          "artifact": ("creator_artifacts", "checkout", "kind=? AND id=?"), "config": ("config", "v", "k=?")}


def _bindings(db, edits, reverse=False):
    with db:
        for kind, key, old, new in edits:
            if reverse:
                old, new = new, old
            table, column, condition = FIELDS[kind]
            row = db.execute(f"SELECT {column} FROM {table} WHERE {condition}", key).fetchone()
            current = row[0] if row else None
            if current == new:
                continue
            if current != old:
                raise ValueError(f"{table} registration changed since the rehearsal")
            if kind == "config" and row is None:
                db.execute("INSERT INTO config VALUES(?,?)", (*key, new))
            elif kind == "config" and new is None:
                db.execute("DELETE FROM config WHERE k=?", key)
            else:
                db.execute(f"UPDATE {table} SET {column}=? WHERE {condition}", [new, *key])


def _configs(plan, recovery, reverse):
    moves = [(m["source"], m["destination"]) for m in plan["moves"]]
    for index, name in enumerate(plan["path_consumers"]):
        path = Path(name)
        if path.is_symlink():
            raise ValueError(f"Review symbolic link to configuration {path}")
        backup = recovery / f"binding-{index}"
        if not backup.exists():
            if reverse:
                continue
            shutil.copy2(path, backup)
        old = backup.read_bytes()
        plist = path.suffix == ".plist"
        loaded = plistlib.loads(old) if plist else json.loads(old)
        changed = _redirect(loaded, moves)
        if changed == loaded:
            continue
        new = plistlib.dumps(changed) if plist else json.dumps(changed).encode()
        if path.read_bytes() not in (old, new):
            raise ValueError(f"External configuration changed since rehearsal: {path}")
        _write(path, old if reverse else new)


def moves_without_digests(moves):
    return [{key: value for key, value in row.items() if key != "sha256"} for row in moves]


def apply(recovery, reverse=False):
    recovery = Path(recovery).resolve()
    plan = json.loads((recovery / "plan.json").read_text())
    home = Path(plan["runtime"])
    moves = plan["moves"]
    if live_home(home):
        locations = ([{**m, "source": m["destination"]} for m in moves] if reverse else moves)
        users = process_bindings(locations)
        if users:
            raise ValueError("Close checkout users before relocation: " +
                             ", ".join(f"{x['name']} (PID {x['pid']})" for x in users))
    with _offline(home), closing(sqlite3.connect((home / "ki.db").as_uri() + "?mode=rw", uri=True)) as db:
        db.row_factory = sqlite3.Row
        edits_path = recovery / "bindings.json"
        edits = json.loads(edits_path.read_text())
        for index, move in enumerate(moves):
            if _walk_digest(recovery / f"repository-{index}") != move["sha256"]:
                raise ValueError(f"Recovery copy no longer matches {move['repository']}")
        if not reverse and not (recovery / "started").exists():
            if _patches(db, plan) != edits:
                raise ValueError("Live registrations have changed. Rehearse the current inventory.")
            # Detect a new owner or destination between rehearsal and cutover.
            current = inventory(db, plan["platform"], plan["workspace"], home)
            if current["issues"] or current["moves"] != moves_without_digests(moves):
                raise ValueError("Checkout inventory has changed. Rehearse the current inventory.")
            for move in moves:
                source = Path(move["source"])
                nested = {Path(m["source"]) for m in moves if m is not move and Path(m["source"]).is_relative_to(source)}
                if _walk_digest(source, nested) != move["sha256"]:
                    raise ValueError(f"Checkout changed since rehearsal: {source}")
            _write(recovery / "started", b"started\n")
        if reverse and not (recovery / "started").exists():
            raise ValueError("There is no applied relocation to roll back")
        # Journal and immutable backups survive interruptions. Repeated runs inspect both endpoints.
        for move in reversed(moves) if reverse else moves:
            a, b = Path(move["source"]), Path(move["destination"])
            src, dest = (b, a) if reverse else (a, b)
            if not src.exists() and dest.is_dir() and not dest.is_symlink():
                excluded = {Path(m["source"]) for m in moves if reverse and m is not move and Path(m["source"]).is_relative_to(dest)}
                if _walk_digest(dest, excluded) != move["sha256"]:
                    raise ValueError(f"Previously moved checkout changed: {dest}")
                continue
            if not src.is_dir() or src.is_symlink() or dest.exists() or dest.is_symlink():
                raise ValueError(f"Inspect conflicting relocation paths {src} and {dest}")
            if _walk_digest(src) != move["sha256"]:
                raise ValueError(f"Checkout changed since rehearsal: {src}")
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            src.rename(dest)
            if _walk_digest(dest) != move["sha256"]:
                raise ValueError(f"Moved checkout failed verification: {dest}")
        _bindings(db, edits, reverse)
        _configs(plan, recovery, reverse)
        return {"repositories": len(moves), "status": "restored" if reverse else "relocated"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "rehearse", "apply", "rollback"))
    parser.add_argument("--home", type=Path, default=Path.home() / "Library/Application Support/KI")
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--workspace", type=Path, default=Path.home() / "Developer/KI")
    parser.add_argument("--launch-agents", type=Path)
    parser.add_argument("--recovery", type=Path, help="Private directory for this rehearsal and its rollback")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action != "inventory" and not args.recovery:
        parser.error("--recovery is required")
    try:
        if args.action in ("apply", "rollback"):
            result = apply(args.recovery, reverse=args.action == "rollback")
        else:
            agents = args.launch_agents
            if agents is None and args.home == Path.home() / "Library/Application Support/KI":
                agents = Path.home() / "Library/LaunchAgents"
            with closing(sqlite3.connect((args.home.resolve() / "ki.db").as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                result = inventory(db, args.source, args.workspace, args.home, agents)
            if args.action == "rehearse":
                rehearse(result, args.recovery)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
