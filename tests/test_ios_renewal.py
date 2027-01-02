"""Synthetic tests only. No Apple, Tailscale or installed KI state is needed."""

import datetime as dt
import hashlib
import io
import json
import plistlib
import tempfile
import unittest
import zipfile
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from ki import ios_renewal as ir


class RenewalTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.clock = 1800000000
        self.bundle = ir.BUNDLES["storylight"]
        self.identity = dict(version="1.0", build="4", extensions=[])
        self.record = dict(name="storylight", bundle=self.bundle, phone="phone", team="SYNTHETIC1",
                           revision="a" * 40, message="Verified.", identity=self.identity, enabled=True, provision=False,
                           expires=self.clock + ir.LEAD, tailscale=False, verified=self.clock - 100)
        self.app = self.folder / "Demo.app"
        self.app.mkdir()
        self.info(self.app, self.bundle)
        self.mock(ir.time, "time", return_value=self.clock)
        self.mock(ir, "HOME", new=self.folder / "home")
        self.mock(ir, "PORTAL", new=self.folder / "portal")
        self.mock(ir, "AGENTS", new=self.folder / "agents")
        self.external = self.mock(ir.subprocess, "run", side_effect=AssertionError("unexpected external tool"))
        self.run = self.mock(ir, "run", side_effect=self.tool)

    def mock(self, obj, key, **kwargs):
        context = patch.object(obj, key, **kwargs)
        self.addCleanup(context.stop)
        return context.start()

    def info(self, target, bundle):
        data = dict(CFBundleIdentifier=bundle, CFBundleVersion="4", CFBundleShortVersionString="1.0")
        (target / "Info.plist").write_bytes(plistlib.dumps(data))

    def tool(self, *args, **kwargs):
        if args[0] in (ir.INSTALL, "/usr/bin/osascript", "/bin/launchctl"):
            return b""
        if args[0] == "/usr/bin/codesign":
            bundle = self.bundle + (".share" if args[-1].suffix == ".appex" else "")
            return plistlib.dumps({"application-identifier": "PREFIX." + bundle,
                                   "com.apple.developer.team-identifier": "SYNTHETIC1"})
        if args[0] == "/usr/bin/security":
            ext = args[-1].parent.suffix == ".appex"
            expiry = self.clock + (5 if ext else 7) * 86400
            return plistlib.dumps(dict(ExpirationDate=dt.datetime.fromtimestamp(expiry, dt.timezone.utc)
                                       .replace(tzinfo=None), TeamIdentifier=["SYNTHETIC1"],
                                       ApplicationIdentifierPrefix=["PREFIX"], Platform=["iOS"],
                                       ProvisionedDevices=["phone"], Entitlements={"application-identifier": "PREFIX.*"}))
        raise AssertionError(args[0])

    def test_only_paired_physical_phones(self):
        def phone(reality="physical", state="connected", mode="enabled", paired="paired"):
            return dict(hardwareProperties=dict(reality=reality, udid="eligible", deviceType="iPhone"),
                        connectionProperties=dict(pairingState=paired, tunnelState=state),
                        deviceProperties=dict(developerModeStatus=mode, name="Demo"))
        items = [phone("simulated"), phone(state="unavailable"), phone(mode="disabled"),
                 phone(paired="unpaired"), phone()]
        self.mock(ir, "device", return_value=dict(devices=items))
        self.assertEqual(list(ir.phones()), [("eligible", "Demo")])

    def test_pinned_archive_and_provisioning(self):
        prefix = "ios/StorylightCompanion/StorylightCompanion.xcodeproj"
        owner = dict(repository="platform/ki", workflow="xcode", xcode_project=prefix, scheme="StorylightCompanion")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("ki/ownership.json", json.dumps(dict(components={"ios-app/storylight-companion": owner})))
            archive.writestr(prefix + "/xcshareddata/xcschemes/StorylightCompanion.xcscheme", "")
        source = buf.getvalue()
        self.record.update(digest=hashlib.sha256(source).hexdigest())
        with self.assertRaises(ir.Blocked):
            ir.build(self.record, self.folder, source + b"tamper")
        self.run.assert_not_called()
        app = self.folder / "DerivedData/Build/Products/Release-iphoneos/Test.app"
        app.mkdir(parents=True)
        self.run.side_effect = None
        for consent in (False, True):
            self.record["provision"] = consent
            self.assertEqual(ir.build(self.record, self.folder, source), app)
            self.assertEqual("-allowProvisioningUpdates" in self.run.call_args.args, consent)
        with self.assertRaises(ir.Blocked):
            ir.snapshot("storylight", "main")

    def test_no_schedule_without_install_or_when_disabled(self):
        with self.assertRaises(ir.Blocked):
            ir.control(Namespace(command="enable", app="storylight"))
        self.record["enabled"] = False
        ir.check(self.folder, self.record)
        self.run.assert_not_called()
        self.assertFalse(ir.AGENTS.exists())

    def test_due_window_and_unknown(self):
        build = self.mock(ir, "build", return_value=self.app)
        deliver = self.mock(ir, "deliver")
        (self.folder / "approved.zip").write_bytes(b"source")
        self.record["expires"] += 1
        ir.renew(self.record, self.folder)
        build.assert_not_called()
        for remaining in (ir.LEAD, -1):
            self.record["expires"] = self.clock + remaining
            ir.renew(self.record, self.folder)
        self.assertEqual(deliver.call_count, 2)
        del self.record["expires"]
        with self.assertRaisesRegex(ir.Blocked, "Unknown"):
            ir.renew(self.record, self.folder)
        self.assertEqual(build.call_count, 2)

    def test_extension_and_profile_identity(self):
        ext = self.app / "PlugIns/Share.appex"
        ext.mkdir(parents=True)
        self.info(ext, self.bundle + ".share")
        self.record["identity"]["extensions"] = [self.bundle + ".share"]
        self.assertEqual(ir.inspect(self.app, self.record)[1], self.clock + 5 * 86400)
        def wrong_device(*args, **kwargs):
            raw = self.tool(*args, **kwargs)
            if args[0] == "/usr/bin/security" and args[-1].parent == ext:
                return plistlib.dumps(dict(plistlib.loads(raw), ProvisionedDevices=["other"]))
            return raw
        self.run.side_effect = wrong_device
        with self.assertRaises(ir.Blocked):
            ir.inspect(self.app, self.record)

    def test_bad_signature_team_bundle_device_or_expiry(self):
        for key in ("team", "bundle", "phone"):
            with self.subTest(key=key), self.assertRaises(ir.Blocked):
                ir.inspect(self.app, dict(self.record, **{key: "wrong"}))
        for days in (7, 8):
            with self.assertRaisesRegex(ir.Blocked, "old profile"):
                ir.inspect(self.app, dict(self.record, expires=self.clock + days * 86400))
        self.run.side_effect = ir.Blocked("signature")
        with self.assertRaisesRegex(ir.Blocked, "signature"):
            ir.inspect(self.app, self.record)

    def test_install_requires_receipt_and_readback(self):
        correct = dict(apps=[dict(bundleIdentifier=self.bundle, version="1.0", bundleVersion="4")])
        success = dict(installedApplications=[dict(bundleID=self.bundle)])
        device = self.mock(ir, "device")
        for sequence in ([correct, success, dict(apps=[])], [correct, dict(installedApplications=[])]):
            device.side_effect = sequence
            with self.assertRaisesRegex(ir.Blocked, "unconfirmed"):
                ir.deliver(self.record, self.app)
            self.assertEqual(self.record["expires"], self.clock + ir.LEAD)
        device.side_effect = [correct, success, correct]
        ir.deliver(self.record, self.app)
        self.assertEqual(self.record["expires"], self.clock + 7 * 86400)
        self.assertEqual(device.call_args_list[-2].args, ("device", "install", "app", "--device", "phone", self.app))

    def test_removed_changed_and_newer_apps(self):
        installed = self.mock(ir, "installed")
        for current, first in ((None, False), (("1.0", "3"), False), (("1.0", "5"), True)):
            installed.return_value = current
            with self.assertRaises(ir.Blocked):
                ir.deliver(self.record, self.app, first=first)

    def test_hosting_is_optional_and_does_not_confirm_renewal(self):
        self.mock(ir, "installed", side_effect=ir.Unreachable("offline"))
        for consent in (False, True, True):
            self.record["tailscale"] = consent
            with self.assertRaises(ir.Blocked):
                ir.deliver(self.record, self.app)
            self.assertEqual(self.record["expires"], self.clock + ir.LEAD)
            self.assertEqual("hosted" in self.record, consent)
            if consent:
                ir.PORTAL.mkdir(exist_ok=True)
                (ir.PORTAL / (self.bundle + ".app.json")).write_text(
                    json.dumps(dict(self.identity, expires=self.record["hosted"])))
        self.assertEqual(sum(call.args[1] == "publish" for call in self.run.call_args_list), 1)

    def test_failed_publish_and_private_errors(self):
        self.record["tailscale"] = True
        self.mock(ir, "installed", side_effect=ir.Unreachable("offline"))
        def fail(*args, **kwargs):
            if args[1] == "publish":
                raise ir.Blocked("Private delivery failed.")
            return self.tool(*args, **kwargs)
        self.run.side_effect = fail
        with self.assertRaisesRegex(ir.Blocked, "delivery failed"):
            ir.deliver(self.record, self.app)
        self.assertNotIn("hosted", self.record)
        self.mock(ir, "build", side_effect=ValueError("sensitive"))
        (self.folder / "approved.zip").write_bytes(b"fixture")
        with self.assertRaises(ir.Blocked):
            ir.check(self.folder, self.record)
        receipt = self.folder / "receipt.json"
        self.assertNotIn("sensitive", receipt.read_text())
        self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
        with patch("sys.stdout", new_callable=io.StringIO) as output:
            ir.show("storylight", self.record)
        for private in ("SYNTHETIC1", "sensitive", "phone"):
            self.assertNotIn(private, output.getvalue())

    def test_schedule_and_disable(self):
        job = ir.schedule("storylight")
        self.assertTrue(job["RunAtLoad"])
        self.assertEqual([slot["Hour"] for slot in job["StartCalendarInterval"]], [0, 6, 12, 18])
        self.assertEqual(job["ProgramArguments"][-2:], ["run", "storylight"])
        folder = ir.HOME / "storylight"
        folder.mkdir(parents=True)
        ir.store(folder, self.record)
        self.mock(ir, "agent")
        with patch("sys.stdout", new_callable=io.StringIO):
            ir.control(Namespace(command="disable", app="storylight"))
        self.assertFalse(json.loads((folder / "receipt.json").read_bytes())["enabled"])
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)

    def test_different_hosted_release_is_preserved(self):
        ir.PORTAL.mkdir()
        (ir.PORTAL / (self.bundle + ".app.json")).write_text(json.dumps(dict(version="2.0", build="5")))
        with self.assertRaisesRegex(ir.Blocked, "different release"):
            ir.publish(self.record, self.app, self.identity, self.clock + 7 * 86400)
        self.run.assert_not_called()

    def test_enroll_enable_and_renew(self):
        self.mock(ir, "snapshot", return_value=b"approved")
        self.mock(ir, "phones", return_value=[("phone", "Demo")])
        self.mock(ir.getpass, "getpass", side_effect=["SYNTHETIC1", "Demo"])
        self.mock(ir, "build", return_value=self.app)
        self.mock(ir, "installed", side_effect=[None] + [("1.0", "4")] * 4)
        device = self.mock(ir, "device", return_value=dict(installedApplications=[dict(bundleID=self.bundle)]))
        self.external.side_effect = None
        self.external.return_value.returncode = 1
        folder = ir.HOME / "storylight"
        receipt = folder / "receipt.json"
        with patch("builtins.input", side_effect=["INSTALL", "ENABLE"]), patch("sys.stdout", new_callable=io.StringIO):
            ir.control(Namespace(command="enroll", app="storylight", revision="a" * 40, provision=True))
            first = json.loads(receipt.read_bytes())
            self.assertFalse(first["enabled"])
            self.assertFalse(ir.AGENTS.exists())
            ir.control(Namespace(command="enable", app="storylight", tailscale=True, tailscale_first=False, provision=False, interval_days=None))
            self.assertEqual((folder / "approved.zip").read_bytes(), b"approved")
            self.assertEqual((folder / "run.py").read_bytes(), Path(ir.__file__).read_bytes())
            self.assertEqual(plistlib.loads(next(ir.AGENTS.glob("*.plist")).read_bytes()), ir.schedule("storylight"))
            self.assertEqual(self.run.call_args.args[1], "bootstrap")
            self.clock += 5 * 86400
            self.mock(ir.time, "time", return_value=self.clock)
            ir.control(Namespace(command="run", app="storylight"))
        renewed = json.loads(receipt.read_bytes())
        self.assertEqual(device.call_count, 2)
        self.assertTrue(renewed["enabled"] and renewed["tailscale"] and renewed["provision"])
        self.assertGreater(renewed["expires"], first["expires"])
        self.assertEqual(renewed["verified"], self.clock)

    def test_unverified_install_cannot_enable(self):
        del self.record["verified"]
        self.record["enabled"] = False
        folder = ir.HOME / "storylight"
        folder.mkdir(parents=True)
        ir.store(folder, self.record)
        with self.assertRaisesRegex(ir.Blocked, "valid installation"):
            ir.control(Namespace(command="enable", app="storylight", tailscale=True, tailscale_first=False, provision=False, interval_days=None))
        self.run.assert_not_called()

    def test_expired_profile_blocked(self):
        self.mock(ir, "profile", return_value=self.clock - 1)
        with self.assertRaisesRegex(ir.Blocked, "expired"):
            ir.inspect(self.app, self.record)

    def test_non_development_install_never_triggers_publication(self):
        self.record["tailscale"] = True
        self.mock(ir, "device", return_value=dict(apps=[dict(bundleIdentifier=self.bundle, defaultApp=True)]))
        with self.assertRaisesRegex(ir.Blocked, "non-development"):
            ir.deliver(self.record, self.app)
        self.assertFalse(any(call.args[1] == "publish" for call in self.run.call_args_list))

    def test_six_day_cycle_and_earlier_expiry(self):
        self.record.update(interval_days=6, verified=self.clock, expires=self.clock + 7 * ir.DAY)
        self.assertEqual(ir.due_at(self.record), self.clock + 6 * ir.DAY)
        self.record["expires"] -= 7200
        self.assertEqual(ir.due_at(self.record), self.clock + 6 * ir.DAY - 7200)
        self.record["expires"] = self.clock + 30 * ir.DAY
        self.assertEqual(ir.due_at(self.record), self.clock + 6 * ir.DAY)
        (self.folder / "approved.zip").write_bytes(b"source")
        self.mock(ir, "build", return_value=self.app)
        deliver = self.mock(ir, "deliver")
        self.mock(ir.time, "time", side_effect=[self.clock + 6 * ir.DAY - 1, self.clock + 6 * ir.DAY])
        ir.renew(self.record, self.folder)
        deliver.assert_not_called()
        ir.renew(self.record, self.folder)
        deliver.assert_called_once()

    def test_private_first_then_xcode_after_unconfirmed_hosting(self):
        self.record.update(tailscale=True, tailscale_first=True)
        self.mock(ir, "installed", return_value=("1.0", "4"))
        device = self.mock(ir, "device", return_value=dict(installedApplications=[dict(bundleID=self.bundle)]))
        previous = self.record["expires"]
        with self.assertRaises(ir.AwaitingInstall):
            ir.deliver(self.record, self.app)
        device.assert_not_called()
        self.assertEqual(self.record["expires"], previous)
        self.assertGreater(self.record["hosted"], previous)
        ir.deliver(self.record, self.app)
        self.assertEqual(sum(c.args[1] == "publish" for c in self.run.call_args_list), 1)
        self.assertEqual(self.record["expires"], self.record["hosted"])
        device.assert_called_once()

    def test_private_failure_or_short_window_uses_xcode_immediately(self):
        self.record.update(tailscale=True, tailscale_first=True)
        self.mock(ir, "installed", return_value=("1.0", "4"))
        device = self.mock(ir, "device", return_value=dict(installedApplications=[dict(bundleID=self.bundle)]))
        publish = self.mock(ir, "publish", side_effect=[ir.Blocked("offline"), None])
        for remaining in (ir.DAY, ir.CHECK_INTERVAL):
            r = dict(self.record, expires=self.clock + remaining)
            ir.deliver(r, self.app)
            self.assertGreater(r["expires"], self.clock + remaining)
        self.assertEqual(publish.call_count, 2)
        self.assertEqual(device.call_count, 2)

    def test_inventory_has_an_independent_job_on_storylights_schedule(self):
        self.assertEqual(ir.BUNDLES["inventory"], "local.ki.inventory-companion")
        storylight = ir.HOME / "storylight"
        storylight.mkdir(parents=True)
        ir.store(storylight, self.record)
        folder = ir.HOME / "inventory"
        folder.mkdir()
        ir.store(folder, dict(self.record, name="inventory", bundle=ir.BUNDLES["inventory"], enabled=False))
        self.mock(ir, "installed", return_value=("1.0", "4"))
        self.external.side_effect = None
        self.external.return_value.returncode = 1
        with patch("builtins.input", return_value="ENABLE"), patch("sys.stdout", new_callable=io.StringIO):
            ir.control(Namespace(command="enable", app="inventory", provision=True,
                                 tailscale=False, tailscale_first=True, interval_days=6))
        job = plistlib.loads((ir.AGENTS / "local.ki.renew.inventory.plist").read_bytes())
        self.assertEqual(job["Label"], "local.ki.renew.inventory")
        self.assertEqual(job["ProgramArguments"][-3:], [str(folder / "run.py"), "run", "inventory"])
        self.assertEqual(job["StartCalendarInterval"], ir.schedule("storylight")["StartCalendarInterval"])
        saved = json.loads((folder / "receipt.json").read_bytes())
        self.assertTrue(all(saved[k] for k in ("enabled", "provision", "tailscale", "tailscale_first")))
        self.assertEqual(saved["interval_days"], 6)
        self.assertEqual(json.loads((storylight / "receipt.json").read_bytes()), self.record)

    def test_activate_existing_verified_enrollment(self):
        self.record["enabled"] = False
        folder = ir.HOME / "storylight"
        folder.mkdir(parents=True)
        ir.store(folder, self.record)
        self.mock(ir, "installed", return_value=("1.0", "4"))
        self.mock(ir, "agent")
        with patch("builtins.input", return_value="ENABLE"), patch("sys.stdout", new_callable=io.StringIO):
            ir.control(Namespace(command="enable", app="storylight", provision=True,
                                 tailscale=False, tailscale_first=True, interval_days=6))
        saved = json.loads((folder / "receipt.json").read_bytes())
        self.assertTrue(all(saved[k] for k in ("provision", "enabled", "tailscale", "tailscale_first")))
        self.assertEqual(saved["interval_days"], 6)
        self.assertEqual(saved["verified"], self.record["verified"])
        self.run.assert_called_once_with(ir.INSTALL, "status", error="Check the private page with ios-install status.")
