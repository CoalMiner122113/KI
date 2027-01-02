#!/usr/bin/env python3
"""Stage one reviewed Savour build for KI. Never load a job or restart KI here."""

import json
import os
from pathlib import Path
import plistlib
import secrets
import shutil
import subprocess
import tempfile


LABEL = "local.ki.savour"
PORT = 18770
SOURCE = Path(__file__).resolve().parent


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        file.write(data)
    os.replace(file.name, path)


def install(user, source, commit, node, dist):
    support = user / "Library/Application Support"
    home = support / "Savour"
    registration = support / "KI/savour-service.json"
    plist = user / "Library/LaunchAgents" / (LABEL + ".plist")
    release = home / "releases" / commit
    if not (dist / "server.mjs").is_file() or not (dist / "public/index.html").is_file():
        raise ValueError("Build Savour before registering it.")
    if plist.exists() and not registration.is_file():
        raise ValueError("An unregistered Savour agent already exists. Review it before installing.")
    commits = []
    if registration.exists():
        prior = json.loads(registration.read_text())
        if prior["service"] != "savour" or prior["home"] != str(home):
            raise ValueError("The previous registration points to another service or data directory.")
        commits = prior["commits"]
        if not isinstance(commits, list) or commits[prior["version"] - 1] != prior["commit"]:
            raise ValueError("Review the previous Savour version history before installing.")
    # The append-only position is the KI release pin. Reinstalling an older commit selects it.
    if commit not in commits:
        commits.append(commit)
    version = commits.index(commit) + 1
    for directory in (home, release.parent, registration.parent, plist.parent):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if home.stat().st_mode & 0o077:
        raise ValueError("The Savour data directory must be private to your account.")
    key = home / "operator.key"
    if not key.exists():
        with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            file.write(secrets.token_urlsafe(32))
    if not release.exists():
        with tempfile.TemporaryDirectory(dir=release.parent) as staging:
            candidate = Path(staging) / "app"
            shutil.copytree(dist, candidate)
            candidate.rename(release)
    record = dict(service="savour", version=version, port=PORT, source=str(source), node=node,
                  commit=commit, commits=commits, home=str(home))
    job = dict(Label=LABEL, RunAtLoad=True, KeepAlive=dict(SuccessfulExit=False),
               WorkingDirectory=str(release), ThrottleInterval=15, Umask=0o077,
               StandardOutPath=str(home / "service.log"), StandardErrorPath=str(home / "service.log"),
               ProgramArguments=[node, str(release / "server.mjs"), "--home", str(home), "--port", str(PORT),
                                 "--release", str(version)])
    previous = plist.read_bytes() if plist.exists() else None
    atomic(plist, plistlib.dumps(job))
    try:
        atomic(registration, json.dumps(record, indent=2).encode())
    except OSError:
        if previous is None:
            plist.unlink()
        else:
            atomic(plist, previous)
        raise
    return registration


def main():
    os.umask(0o077)
    node = shutil.which("node")
    if not node or subprocess.run([node, "-e", """
        const [major, minor] = process.versions.node.split(".").map(Number);
        if (major < 22 || (major === 22 && minor < 13)) process.exit(1);
        require("node:sqlite");
    """]).returncode:
        raise SystemExit("Install Node 22.13 or newer.")
    if subprocess.check_output(["git", "status", "--porcelain", "--", "."], cwd=SOURCE):
        raise SystemExit("Use a reviewed, committed Savour checkout.")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True).strip()
    loaded = subprocess.run(["/bin/launchctl", "print", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    if loaded.returncode != 113 and b"Could not find service" not in loaded.stderr:
        raise SystemExit("Check the Savour agent and stop it in KI before updating.")
    # Rebuild from the selected source into an empty directory, never copy a stale dist tree.
    with tempfile.TemporaryDirectory() as root:
        dist = Path(root) / "dist"
        subprocess.run([node, "build.mjs", str(dist)], cwd=SOURCE, check=True)
        install(Path.home(), SOURCE.parents[1], commit, node, dist)
    print("Registered Savour at " + commit + ". Reload KI before using Services → Savour → Start.")


if __name__ == "__main__":
    main()
