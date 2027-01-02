#!/usr/bin/env python3
"""Install KI as a per-user login service or open the operator interface."""

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

HOME = Path.home() / "Library/Application Support/KI"
LABEL = "local.ki.hub"
URL = "http://127.0.0.1:18765"
AGENT = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
DOMAIN = f"gui/{os.getuid()}"


def install():
    os.umask(0o077)
    HOME.mkdir(parents=True, exist_ok=True)
    app = HOME / "app"
    package = Path(__file__).resolve().parent / "ki"
    shutil.copytree(
        package,
        app / "ki",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    feature = "specs/016-storylight-companion"
    shutil.copytree(package.parent / feature, app / feature, dirs_exist_ok=True)
    learning_spec = Path("specs/023-learning-workspace/spec.md")
    (app / learning_spec).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(package.parent / learning_spec, app / learning_spec)
    agent = dict(
        Label=LABEL,
        ProgramArguments=[sys.executable, "-m", "ki.server", "--source-checkout", str(package.parent),
                          "--device-port", "18769"],
        WorkingDirectory=str(app),
        RunAtLoad=True,
        KeepAlive=dict(SuccessfulExit=False),
        ThrottleInterval=15,
        StandardErrorPath=str(HOME / "hub.log"),
        StandardOutPath=str(HOME / "hub.log"),
    )
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    AGENT.write_bytes(plistlib.dumps(agent))
    if (
        subprocess.run(
            ["launchctl", "print", DOMAIN + "/" + LABEL], capture_output=True
        ).returncode
        == 0
    ):
        subprocess.run(["launchctl", "bootout", DOMAIN + "/" + LABEL], check=True)
    bootstrap = ["launchctl", "bootstrap", DOMAIN, str(AGENT)]
    for attempt in range(5):
        result = subprocess.run(bootstrap, capture_output=True, text=True)
        if result.returncode == 0:
            break
        # launchd can briefly reject bootstrap while the old job is unloading.
        if result.returncode != 5 or attempt == 4:
            raise SystemExit(result.stderr.strip() or "Could not load the KI LaunchAgent.")
        time.sleep(1)
    for _ in range(80):
        try:
            with urlopen(URL + "/health", timeout=2):
                print("KI is serving at " + URL)
                return
        except OSError:
            time.sleep(0.25)
    raise SystemExit("KI did not become ready. Inspect " + str(HOME / "hub.log"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["ios"]:
        from ki.ios_renewal import main
        sys.exit(main(sys.argv[2:]))
    parser = argparse.ArgumentParser(epilog="For companion renewals, see ki_ctl.py ios --help.")
    parser.add_argument("action", choices=["install", "open"])
    if parser.parse_args().action == "install":
        install()
    else:
        # Supply the key as a fragment so it never enters a URL request or log.
        subprocess.run(
            ["open", URL + "/#key=" + (HOME / "key.key").read_text().strip()],
            check=True,
        )
