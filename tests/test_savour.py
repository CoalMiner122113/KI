"""Savour release staging and supervisor ownership. Never operate a live job."""

import json
from pathlib import Path
import plistlib
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

from ki import creator_catalog, ownership, service_savour as adapter
from ki.engine import Hub
from services.savour.install import install


class SavourTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        dist = self.root / "dist"
        (dist / "public").mkdir(parents=True)
        (dist / "public/index.html").write_text("fixture")
        (dist / "server.mjs").write_text("fixture")
        self.args = self.root, Path.cwd(), "a" * 40, "/test/node", dist
        self.record = install(*self.args)
        with patch.object(Path, "home", return_value=self.root):
            self.service = adapter.Service(self.record)
        self.job = self.service.plist

    def test_registration_is_stopped_preserves_key_and_rolls_back(self):
        hub = Hub(self.root / "hub")
        self.addCleanup(hub.db.close)
        hub.source_checkout = Path.cwd()
        hub.setting("workspace_root", str(self.root))
        savour = ownership.resolve(hub, "service/savour")
        phone = ownership.resolve(hub, "ios-app/savour-companion")
        self.assertTrue(ownership.owns(savour, "services/savour/server.ts"))
        self.assertTrue(ownership.owns(savour, "ki/service_savour.py"))
        self.assertFalse(ownership.owns(ownership.resolve(hub, "service/ki"), "ki/service_savour.py"))
        self.assertTrue(ownership.owns(phone, phone["xcode_project"]))
        self.assertTrue((Path(phone["checkout"]) / phone["xcode_project"]).is_dir())
        record = json.loads(self.record.read_text())
        self.assertEqual(record["commit"], "a" * 40)
        key = self.service.home / "operator.key"
        first = key.read_bytes()
        self.assertTrue(len(first) == 43 and first not in self.job.read_bytes() + self.record.read_bytes())
        install(*self.args)
        self.assertTrue(first == key.read_bytes())
        previous = self.job.read_bytes()
        from services.savour import install as installer

        write = installer.atomic

        def interrupt(path, data):
            if path == self.record:
                raise OSError("fixture interruption")
            write(path, data)

        with patch.object(installer, "atomic", interrupt), self.assertRaises(OSError):
            install(self.root, Path.cwd(), "b" * 40, "/test/node", self.args[-1])
        self.assertEqual(previous, self.job.read_bytes())
        self.assertEqual(record, json.loads(self.record.read_text()))
        install(self.root, Path.cwd(), "b" * 40, "/test/node", self.args[-1])
        self.assertEqual(adapter.Service(self.record).release["version"], 2)
        install(*self.args)
        hub.savour_service = adapter.Service(self.record)
        self.assertEqual(creator_catalog.active_service_version(hub, "savour"), 1)
        for version, commit in enumerate(["a" * 40, "b" * 40], 1):
            self.assertEqual(creator_catalog.release(hub, "service", "savour", version)["runtime"]["commit"], commit)

    def test_verified_launch_restart_stop_and_handoff(self):
        state = {"pid": None}
        actions = []
        service = self.service

        def launchctl(*command):
            if command[0] != "print":
                actions.append(command)
                state["pid"] = {"bootstrap": 51, "kickstart": 52, "bootout": None}[command[0]]
            pid = state["pid"]
            output = f"path = {self.job}\npid = {pid}\n" if pid else ""
            return CompletedProcess([], 0 if pid or command[0] != "print" else 113, output, "")

        def listener(port):
            return dict(address=f"127.0.0.1:{port}", owner="node", pid=state["pid"])

        ready = dict(service="savour", status="ready", version=1, commit="a" * 40)
        with patch.object(adapter, "launchctl", launchctl), patch.object(adapter, "_listener", listener), \
                patch.object(adapter, "health", return_value=ready):
            self.assertEqual(service.status()["state"], "stopped")
            self.assertEqual(service.action("start")["pid"], 51)
            self.assertEqual(service.action("start")["state"], "ready")
            self.assertTrue(service.handoff()["url"] != service.handoff()["url"])
            self.assertEqual(service.action("restart")["pid"], 52)
            ready["commit"] = "b" * 40
            self.assertEqual(service.status()["state"], "unhealthy")
            with self.assertRaises(ValueError):
                service.handoff()
            self.assertEqual(service.action("stop")["state"], "stopped")
        self.assertEqual(actions, [("bootstrap", service.domain, str(self.job)),
                                   ("kickstart", "-k", service.target), ("bootout", service.target)])

    def test_conflicts_never_signal_or_offer_login(self):
        foreign = dict(pid=55, address="127.0.0.1:18770", owner="other")
        with patch.object(adapter, "launchctl", return_value=CompletedProcess([], 113, "", "")) as control, \
                patch.object(adapter, "_listener", return_value=foreign):
            self.assertEqual(self.service.status()["state"], "conflict")
            for action in ("start", "stop", "restart"):
                with self.assertRaises(ValueError):
                    self.service.action(action)
            with self.assertRaises(ValueError):
                self.service.handoff()
            self.assertTrue(all(command.args[0] == "print" for command in control.call_args_list))
            self.job.write_bytes(plistlib.dumps(dict(Label="other")))
            self.assertEqual(self.service.status()["state"], "unavailable")
            with self.assertRaises(ValueError):
                self.service.action("start")
