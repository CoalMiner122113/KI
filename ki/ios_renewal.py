"""Local Mac companion renewals. This file is also the standalone per-app login job."""

import argparse
import datetime as dt
import fcntl
import fnmatch
import getpass
import hashlib
import io
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home() / "Library/Application Support/KI/ios-renewal"
AGENTS = Path.home() / "Library/LaunchAgents"
INSTALL = Path.home() / ".local/bin/ios-install"
PORTAL = Path.home() / "Library/Application Support/iOS Install"
BUNDLES = {name: "local.ki." + name + "-companion" for name in ("storylight", "creator", "learning", "inventory")}
BUNDLES["wishlist"] = "ki.wishlist.companion"
LEAD = 48 * 3600
DAY = 86400
CHECK_INTERVAL = 6 * 3600


class Blocked(Exception):
    """Only fixed, non-private messages may reach status or notifications."""


class Unreachable(Blocked):
    """Only a failed device query can trigger private fallback."""


class AwaitingInstall(Blocked):
    """A verified private package is ready for the operator."""


def require(ok, message):
    if not ok:
        raise Blocked(message)


def run(*args, error, timeout=60, cwd=None):
    try:
        result = subprocess.run(args, capture_output=True, cwd=cwd, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise Blocked(error) from None
    require(result.returncode == 0, error)
    return result.stdout


def device(*args, timeout=20):
    data = json.loads(run("/usr/bin/xcrun", "devicectl", *args, "--json-output", "-",
                          "--timeout", str(timeout), timeout=timeout + 10,
                          error="Check the Xcode pairing, unlock the iPhone and reconnect."))
    require(data["info"]["outcome"] == "success", "Xcode could not confirm the device operation.")
    return data["result"]


def phones():
    for item in device("list", "devices")["devices"]:
        hw, conn = item["hardwareProperties"], item["connectionProperties"]
        if (hw.get("reality") == "physical" and hw.get("deviceType") == "iPhone"
                and conn.get("pairingState") == "paired" and hw.get("udid")
                and conn.get("tunnelState") in ("connected", "disconnected")
                and item["deviceProperties"].get("developerModeStatus") == "enabled"):
            yield hw["udid"], item["deviceProperties"].get("name")


def installed(record):
    bundle = record["bundle"]
    try:
        apps = device("device", "info", "apps", "--device", record["phone"],
                      "--include-default-apps", "--bundle-id", bundle)["apps"]
    except Blocked as exc:
        raise Unreachable(str(exc)) from exc
    require(not any(a.get("defaultApp") or a.get("builtByDeveloper") is False
                    for a in apps if a["bundleIdentifier"] == bundle),
            "A non-development copy is installed. Review the app on the phone.")
    return next(((a["version"], a["bundleVersion"]) for a in apps if a["bundleIdentifier"] == bundle), None)


def snapshot(name, revision):
    require(re.fullmatch("[a-f0-9]{40}", revision), "Supply a reviewed full Git commit hash.")
    git = ("/usr/bin/git", "--no-replace-objects", "-C", ROOT)
    require(run(*git, "cat-file", "-t", revision, error="Cannot locate the approved commit.").strip()
            == b"commit", "A commit is required.")
    paths = ["ki/ownership.json", "ios/" + name.title() + "Companion"]
    if name == "creator":
        paths.append("ki/web/creator")
    return run(*git, "archive", "--format=zip", revision, *paths, error="Cannot export companion sources.")


def project(name, source, work):
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        archive.extractall(work)
    components = json.loads((work / "ki/ownership.json").read_bytes())["components"]
    owner = components["ios-app/" + name + "-companion"]
    folder = name.title() + "Companion"
    path = Path("ios", folder, folder + ".xcodeproj")
    require(owner["repository"] == "platform/ki" and owner["workflow"] == "xcode"
            and owner["xcode_project"] == str(path), "Review the companion's Xcode ownership.")
    # Older Wishlist registry entries use the project name for both platforms.
    scheme = "Wishlist iOS" if name == "wishlist" else owner["scheme"]
    require((work / path / "xcshareddata/xcschemes" / (scheme + ".xcscheme")).is_file(),
            "The shared iPhone scheme is missing.")
    return work / path, scheme


def profile(target, bundle, record):
    error = "Check the signed app, extensions, team and registered iPhone in Xcode."
    signed = plistlib.loads(run("/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", target,
                               error=error))
    data = plistlib.loads(run("/usr/bin/security", "cms", "-D", "-i", target / "embedded.mobileprovision",
                             error=error))
    team = record["team"]
    app_id = signed["application-identifier"]
    require(team in data["TeamIdentifier"] and signed["com.apple.developer.team-identifier"] == team
            and record["phone"] in data["ProvisionedDevices"] and "iOS" in data["Platform"]
            and any(app_id == prefix + "." + bundle for prefix in data["ApplicationIdentifierPrefix"])
            and fnmatch.fnmatchcase(app_id, data["Entitlements"]["application-identifier"]), error)
    return data["ExpirationDate"].replace(tzinfo=dt.timezone.utc).timestamp()


def inspect(app, record):
    # The host skill verifies deep signatures, the iPhone platform and provisioning.
    run(INSTALL, "check", app, error="ios-install could not verify this build. Check signing in Xcode.")
    info = plistlib.loads((app / "Info.plist").read_bytes())
    bundle = record["bundle"]
    require(info["CFBundleIdentifier"] == bundle, "The companion bundle ID changed.")
    expires = profile(app, bundle, record)
    extensions = []
    for target in app.rglob("*.appex"):
        identifier = plistlib.loads((target / "Info.plist").read_bytes())["CFBundleIdentifier"]
        require(identifier.startswith(bundle + "."), "Unexpected companion extension.")
        extensions.append(identifier)
        expires = min(expires, profile(target, identifier, record))
    identity = dict(version=str(info["CFBundleShortVersionString"]), build=str(info["CFBundleVersion"]),
                    extensions=sorted(extensions))
    require(identity == record.get("identity", identity), "The approved version or extensions changed.")
    require(expires > time.time(), "The signed build has expired.")
    require(expires > record.get("expires", 0), "Xcode reused an old profile. Check automatic signing.")
    return identity, expires


def build(record, work, source):
    require(hashlib.sha256(source).hexdigest() == record["digest"], "The approved source archive changed.")
    path, scheme = project(record["name"], source, work)
    derived = work / "DerivedData"
    provision = ["-allowProvisioningUpdates"] if record["provision"] else []
    run("/usr/bin/xcodebuild", "-quiet", "-project", path, "-scheme", scheme,
        "-configuration", "Release", "-destination", "generic/platform=iOS",
        "-derivedDataPath", derived, *provision, "DEVELOPMENT_TEAM=" + record["team"], "build",
        cwd=path.parent, timeout=1200, error="Check the pinned build, Apple sign-in and signing in Xcode.")
    apps = list((derived / "Build/Products/Release-iphoneos").glob("*.app"))
    require(len(apps) == 1, "Expected one signed iPhone app.")
    return apps[0]


def version(value):
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,2}", value), "Review the installed version manually.")
    return tuple(map(int, (value.split(".") + ["0", "0"])[:3]))


def publish(record, app, identity, expires):
    # A manual publication may have replaced our previous build.
    index = PORTAL / (record["bundle"] + ".app.json")
    if index.exists():
        hosted = json.loads(index.read_bytes())
        require(all(str(hosted[key]) == identity[key] for key in ("version", "build")),
                "A different release is hosted. Review the private page before replacing it.")
        if hosted["expires"] >= expires:
            require(hosted["expires"] == record.get("hosted"),
                    "A separate build is hosted. Review it with ios-install status.")
            run(INSTALL, "status", error="Check the private page with ios-install status.")
            return
    run(INSTALL, "publish", app, timeout=240,
        error="Private delivery failed. Check ios-install status and reconnect the iPhone.")
    record["hosted"] = expires


def due_at(record):
    if record.get("interval_days"):
        return min(record["verified"] + record["interval_days"] * DAY, record["expires"] - DAY)
    return record["expires"] - LEAD


def deliver(record, app, first=False):
    identity, expires = inspect(app, record)
    expected = identity["version"], identity["build"]
    private_first = not first and record.get("tailscale_first") and record["tailscale"]
    try:
        current = installed(record)
    except Unreachable:
        if first or not record["tailscale"]:
            raise
        publish(record, app, identity, expires)
        raise AwaitingInstall("Private build available. Open in Safari and confirm Install, or reconnect to Xcode.") from None

    if first and current:
        require(all(version(new) >= version(old) for new, old in zip(expected, current)),
                "Refusing to downgrade the installed app. Review a newer commit.")
    if not first:
        require(current == expected, "The installed app changed or was removed. Review enrollment.")
    if private_first:
        # The old installed deadline stays authoritative until a device install is verified.
        if record.get("hosted", 0) <= record["expires"]:
            try:
                publish(record, app, identity, expires)
            except (Blocked, OSError, ValueError, KeyError, TypeError):
                pass  # Direct delivery can still succeed when the private site is unavailable.
            else:
                if record["expires"] - time.time() > CHECK_INTERVAL:
                    raise AwaitingInstall("Open the private page in Safari and confirm Install. Xcode fallback at next check.")
        require(expires >= record.get("hosted", 0), "Xcode returned a shorter profile than the private build.")
    result = device("device", "install", "app", "--device", record["phone"], app, timeout=180)
    require(any(item.get("bundleID") == record["bundle"] for item in result["installedApplications"])
            and installed(record) == expected, "Install unconfirmed. Check the paired iPhone in Xcode.")
    record.update(identity=identity, expires=expires, verified=time.time(), message="Xcode installation verified.")


def renew(record, folder):
    if not record.get("enabled"):
        return
    now = time.time()
    record["checked"] = now
    require(record.get("verified") and record.get("expires") and record.get("identity"),
            "Unknown installed expiry. Enroll again.")
    if now < due_at(record):
        record["message"] = "Outside the renewal window."
        return
    with tempfile.TemporaryDirectory(dir=folder) as work:
        app = build(record, Path(work), (folder / "approved.zip").read_bytes())
        deliver(record, app)


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
    os.replace(stream.name, path)


def store(folder, record):
    save(folder / "receipt.json", json.dumps(record).encode())


def schedule(name):
    return dict(Label="local.ki.renew." + name, RunAtLoad=True,
                ProgramArguments=["/usr/bin/python3", "-I", str(HOME / name / "run.py"), "run", name],
                StartCalendarInterval=[dict(Hour=h, Minute=15) for h in (0, 6, 12, 18)])


def agent(name, enable):
    job = schedule(name)
    file = AGENTS / (job["Label"] + ".plist")
    domain = f"gui/{os.getuid()}"
    target = domain + "/" + job["Label"]
    loaded = subprocess.run(["/bin/launchctl", "print", target], capture_output=True).returncode == 0
    require((not file.exists() and not loaded) or (file.is_file() and plistlib.loads(file.read_bytes()) == job),
            "An unrelated login job uses the renewal label. Left it unchanged.")
    if enable:
        require(not loaded, "Disable the existing renewal job before enabling again.")
        AGENTS.mkdir(parents=True, exist_ok=True)
        save(file, plistlib.dumps(job))
        try:
            run("/bin/launchctl", "bootstrap", domain, file, error="Could not load the renewal job.")
        except Blocked:
            file.unlink(missing_ok=True)
            raise
    else:
        if loaded:
            run("/bin/launchctl", "bootout", target, error="Renewal disabled. Check the login job.")
        file.unlink(missing_ok=True)


def show(name, record):
    def stamp(field):
        value = record.get(field)
        return dt.datetime.fromtimestamp(value, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if value else "unknown"

    if not record:
        print(f"{name} · off · no verified install")
        return
    state = "scheduled" if record["enabled"] else "off"
    print(f"{name} · {state} · revision {record['revision'][:12]} · last verified install expires {stamp('expires')}")
    mode = "Xcode only"
    if record["tailscale"]:
        mode = "Tailscale first, Xcode fallback" if record.get("tailscale_first") else "Xcode first, private fallback"
    print(f"  Apple provisioning updates {'allowed' if record['provision'] else 'off'} · {mode}")
    if record["enabled"] and record.get("verified") and record.get("expires"):
        due = dt.datetime.fromtimestamp(due_at(record)).astimezone()
        interval = f"every {record['interval_days']} days" if record.get("interval_days") else "48 hours before expiry"
        print(f"  Renew {interval} · window opens {due:%Y-%m-%d %H:%M %Z}")
    print(f"  Last check {stamp('checked')} · {record['message']}")
    if record.get("hosted"):
        print(f"  Last private build expires {stamp('hosted')} · run ios-install status for the Safari link.")


def enroll(name, options, folder):
    source = snapshot(name, options.revision)
    available = list(phones())
    require(len(available) == 1, "Connect one paired physical iPhone with Developer Mode enabled.")
    team = getpass.getpass("Xcode development team ID (hidden): ").strip()
    require(re.fullmatch("[A-Z0-9]{10}", team), "Expected a 10-character development team ID.")
    udid, device_name = available[0]
    require(device_name and getpass.getpass("Paired iPhone name in Xcode (hidden): ") == device_name,
            "The iPhone name did not match. Check Xcode Device Hub.")
    record = dict(name=name, team=team, phone=udid, bundle=BUNDLES[name], enabled=False,
                  digest=hashlib.sha256(source).hexdigest(), revision=options.revision,
                  provision=options.provision, tailscale=False)
    print(f"{name} · {options.revision} · allow Xcode provisioning updates: {options.provision}")
    require(input("Confirm the only available iPhone in Xcode. Type INSTALL to build and install: ") == "INSTALL",
            "Enrollment cancelled.")
    with tempfile.TemporaryDirectory(dir=folder) as work:
        app = build(record, Path(work), source)
        deliver(record, app, first=True)
    save(folder / "approved.zip", source)
    store(folder, record)
    return record


def check(folder, record):
    if not record["enabled"]:
        return
    try:
        renew(record, folder)
    except Exception as exc:
        # Tool diagnostics can contain account or device identifiers. Never persist them.
        record["message"] = str(exc) if isinstance(exc, Blocked) else "Check the build and Xcode device status."
        store(folder, record)
        notice = ('Open your private iPhone Builds page in Safari and confirm Install.'
                  if isinstance(exc, AwaitingInstall) else 'Check ki_ctl.py ios status on this Mac.')
        run("/usr/bin/osascript", "-e", f'display notification "{notice}" '
            'with title "KI companion renewal needs attention"', error="Check renewal status on this Mac.")
        raise Blocked(record["message"]) from None
    store(folder, record)


def control(options):
    name = options.app
    folder = HOME / name
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        receipt = folder / "receipt.json"
        record = json.loads(receipt.read_bytes()) if receipt.is_file() else {}
        if options.command == "enroll":
            require(not record.get("enabled"), "Disable renewals before changing enrollment.")
            record = enroll(name, options, folder)
        else:
            require(record and record["name"] == name and record["bundle"] == BUNDLES[name],
                    "Enroll this companion first.")
            if options.command == "enable":
                require(not record["enabled"], "Already scheduled. Disable first to change options.")
                require(record.get("verified") and record.get("expires", 0) > time.time() and record.get("identity"),
                        "Establish a valid installation first.")
                identity = record["identity"]
                require(installed(record) == (identity["version"], identity["build"]),
                        "Reconnect the enrolled iPhone and verify the app.")
                private_first = options.tailscale_first
                provision = options.provision or record["provision"]
                if options.tailscale or private_first:
                    run(INSTALL, "status", error="Check the private page with ios-install status.")
                print(f"Schedule {name} at {record['revision']} · Apple provisioning updates: "
                      f"{provision} · Tailscale first: {private_first} · private fallback: {options.tailscale}")
                if options.interval_days:
                    print(f"Renew every {options.interval_days} days, with a one-day signing margin.")
                require(input("After checking the app on the iPhone, type ENABLE to schedule: ") == "ENABLE",
                        "Scheduling cancelled.")
                save(folder / "run.py", Path(__file__).read_bytes())
                agent(name, True)
                record.update(enabled=True, tailscale=options.tailscale or private_first,
                              tailscale_first=private_first, provision=provision, interval_days=options.interval_days)
                store(folder, record)
            elif options.command == "disable":
                record.update(enabled=False, tailscale=False, tailscale_first=False)
                store(folder, record)
                agent(name, False)
            else:
                check(folder, record)
        show(name, record)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ki_ctl.py ios", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Show local receipts without contacting a device")
    for command in ("enroll", "enable", "disable", "run"):
        sub = commands.add_parser(command)
        sub.add_argument("app", choices=sorted(BUNDLES))
        if command == "enroll":
            sub.add_argument("--revision", required=True, help="Reviewed full commit SHA for the app")
            sub.add_argument("--provision", action="store_true", help="Allow Apple signing updates on every build")
        if command == "enable":
            routes = sub.add_mutually_exclusive_group()
            routes.add_argument("--tailscale", action="store_true", help="Allow private ios-install publication if offline")
            routes.add_argument("--tailscale-first", action="store_true", help="Publish privately first, then use Xcode")
            sub.add_argument("--interval-days", type=int, choices=range(1, 7), help="Renew this often, leaving a day before expiry")
            sub.add_argument("--provision", action="store_true", help="Allow Xcode to refresh signing assets when due")
    options = parser.parse_args(argv)
    try:
        if options.command == "status":
            for name in sorted(BUNDLES):
                receipt = HOME / name / "receipt.json"
                show(name, json.loads(receipt.read_bytes()) if receipt.is_file() else {})
            return 0
        require(sys.platform == "darwin", "iPhone renewal requires a Mac with Xcode.")
        if options.command in ("enable", "enroll"):
            require(sys.stdin.isatty(), "Use an interactive Mac terminal for enrollment and activation.")
        os.umask(0o077)
        control(options)
        return 0
    except Blocked as exc:
        print(exc, file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException, zipfile.BadZipFile):
        print("Check the private renewal files, signed app and Xcode device connection.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
