"""Filesystem and Git operations for Creator-owned project checkouts."""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath

FOLDERS = ("specs", "prototypes", "src", "tests")
IGNORE = ".env\n.env.*\n__pycache__/\n*.pyc\n.DS_Store\n/runtime/\n/private/\n"


class Conflict(ValueError):
    """The working copy, revision, or approval no longer matches."""


def root(hub):
    return Path(hub.config("creator_project_root", str(Path(hub.config("workspace_root", None) or Path.home() / "Developer/KI") / "projects"))).expanduser().resolve()


def location(hub, title, project):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project):
        raise ValueError("Invalid project checkout ID")
    return str(root(hub) / project)


def git(repo, *args, index=None, required=True):
    executable = shutil.which("git") or ("/usr/bin/git" if Path("/usr/bin/git").is_file() else None)
    if not executable:
        raise ValueError("Install Git before provisioning a Creator project")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = subprocess.run(
        [executable, "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
         "-C", str(repo), *args], capture_output=True, timeout=15, env=env,
    )
    if result.returncode:
        if required:
            reason = result.stderr.decode(errors="replace").strip()
            raise ValueError(reason or "Git could not complete the operation")
        return None
    return result.stdout


def provision(path, project):
    repo = Path(path)
    repo.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = repo / ".creator-provisioning"
    owner = repo / ".git" / "ki-creator-owner"
    if repo.is_symlink() or (repo / ".git").is_symlink() or owner.is_symlink():
        raise Conflict("Creator cannot provision through a symbolic link")
    if not repo.exists():
        repo.mkdir(mode=0o700)
        with marker.open("x") as f:
            f.write(project)
    if owner.is_file() and not owner.is_symlink() and owner.read_text() == project:
        if marker.is_file() and not marker.is_symlink() and marker.read_text() == project:
            marker.unlink()
        return
    if marker.is_symlink() or not marker.is_file() or marker.read_text() != project:
        raise Conflict(f"Creator cannot confirm ownership of {repo}. Existing files were left in place.")
    git(repo, "init", "--quiet")
    for folder in FOLDERS:
        child = repo / folder
        if child.is_symlink():
            raise Conflict("A project folder became a symbolic link")
        child.mkdir(exist_ok=True)
    ignore = repo / ".gitignore"
    if not ignore.exists() and not ignore.is_symlink():
        with ignore.open("x") as f:
            f.write(IGNORE)
    owner.write_text(project)
    marker.unlink()


def checkout(project):
    path = Path(project["repo"])
    owner = path / ".git" / "ki-creator-owner"
    if path.resolve() != path or (path / ".git").is_symlink() or owner.is_symlink() or not owner.is_file() or owner.read_text() != project["id"]:
        raise Conflict("Creator cannot verify this project's checkout")
    return path


def file_path(repo, name):
    parts = PurePosixPath(name)
    if parts.is_absolute() or not parts.parts or ".." in parts.parts or any(p == ".git" for p in parts.parts):
        raise ValueError("Invalid project file path")
    path = repo.joinpath(*parts.parts)
    if path.resolve() != path:
        raise Conflict(f"{name} points outside its expected project location")
    return path


def read(repo, name):
    p = file_path(repo, name)
    if not p.exists():
        return None
    if not p.is_file() or p.stat().st_size > 2_000_000:
        raise ValueError(f"{name} is not a supported project file")
    return p.read_bytes()


def write(repo, name, content, expected):
    path = file_path(repo, name)
    old = read(repo, name)
    if old == content:
        return
    if old != expected:
        raise Conflict(f"{name} changed outside Creator. Review or import the edit first.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(content)
            file.close()
            if read(repo, name) != expected:
                raise Conflict(f"{name} changed during save. Retry after reviewing the file.")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def hashes(files):
    return {key: hashlib.sha256(value).hexdigest() for key, value in files.items()}


def head(repo):
    value = git(repo, "rev-parse", "--verify", "HEAD", required=False)
    return value.decode().strip() if value else None


def _verify_tree(repo, commit, files):
    for name, value in files.items():
        if git(repo, "show", f"{commit}:{name}", required=False) != value:
            raise Conflict(f"The Git checkpoint does not contain the reviewed bytes of {name}")


def checkpoint(repo, receipt, files, message, *, automation_author=False):
    """Use an isolated index for staging; touch only matching approved paths in the live index."""
    expected = receipt["parent"]
    token = "KI-Creator-Checkpoint: " + receipt["id"]
    paths = list(files)
    current = head(repo)
    matched = current and token in git(repo, "log", "-1", "--format=%B", current).decode()
    if not matched and current != expected:
        raise Conflict("Git HEAD changed. Review the checkout before retrying the checkpoint.")
    for name, value in files.items():
        if read(repo, name) != value:
            raise Conflict(f"{name} differs from the reviewed checkpoint")
    live_staged = git(repo, "diff", "--cached", "--name-only", "-z", "--", *paths)
    if live_staged and not matched:
        raise Conflict("A checkpoint file has staged edits. Review or unstage it before retrying.")
    if matched:
        parent = git(repo, "rev-parse", "--verify", f"{current}^", required=False)
        if (parent.decode().strip() if parent else None) != expected:
            raise Conflict("The recovered checkpoint has an unexpected Git parent")
        _verify_tree(repo, current, files)
    else:
        author = []
        for field, fallback in (("name", "KI Creator"), ("email", "creator@ki.invalid")):
            configured = git(repo, "config", "--get", "user." + field, required=False)
            if not configured or not configured.strip():
                if not automation_author:
                    raise ValueError("Set a Git author name and email in the project brief before committing")
                author += ["-c", f"user.{field}={fallback}"]
        git_dir = Path(git(repo, "rev-parse", "--absolute-git-dir").decode().strip())
        with tempfile.TemporaryDirectory(prefix="ki-checkpoint-", dir=git_dir) as directory:
            index = Path(directory) / "index"
            if expected:
                git(repo, "read-tree", expected, index=index)
            git(repo, "add", "--", *paths, index=index)
            tree = git(repo, "write-tree", index=index).decode().strip()
            _verify_tree(repo, tree, files)
            args = ["commit-tree", tree, "-m", message, "-m", token]
            if expected:
                args += ["-p", expected]
            current = git(repo, *author, *args).decode().strip()
            if git(repo, "diff", "--cached", "--name-only", "-z", "--", *paths):
                raise Conflict("A checkpoint file was staged during review. Retry after reviewing it.")
            git(repo, "update-ref", "HEAD", current, expected or "0" * len(current))
    for attempt in range(3):
        if head(repo) != current:
            raise Conflict("Git HEAD changed before the checkpoint could be recorded")
        staged = git(repo, "diff", "--cached", "--name-only", "-z", "--", *paths)
        for raw in staged.split(b"\0"):
            if not raw:
                continue
            name = raw.decode()
            index_value = git(repo, "show", f":{name}", required=False)
            old_value = git(repo, "show", f"{expected}:{name}", required=False) if expected else None
            if index_value != old_value:
                raise Conflict("A checkpoint file was staged after the commit. Review the staged edit before recovery.")
        try:
            git(repo, "reset", "--quiet", current, "--", *paths)
            break
        except ValueError as error:
            if attempt == 2 or "index.lock" not in str(error) or "File exists" not in str(error):
                raise
            time.sleep(0.1 * (attempt + 1))
    for name, value in files.items():
        if read(repo, name) != value:
            raise Conflict(f"{name} changed while the checkpoint was being recorded")
    return current
