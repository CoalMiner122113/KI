"""PD-01 through PD-05. Synthetic records and read-only host probe fixtures."""

import json
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ki import creator, service, service_builder, service_comfyui, service_learning
from ki.chat import OpenCode
from ki.desktop import Desktop
from ki.engine import Hub
from ki.server import Handler, Queue


def seed(hub):
    project = creator.create(hub, "Fixture project")["id"]
    creator.store(hub, dict(creator.load(hub, project), project_baseline={"markdown": "# Saved outline"}))
    hub.schedule(dict(tool="sum-values", v=1, time="13:00", zone="UTC", enabled=False,
                      input={"values": [2, 3]}, missed="skip"))
    run = hub.submit("sum-values", 1, {"values": [2, 3]})
    with hub.db:
        hub.db.execute("UPDATE runs SET state='completed',result=? WHERE id=?", ('{"total":5}', run))
        hub.db.execute("INSERT INTO suites VALUES('fixture',1,'[]')")
        for name, port in (("alpha", 19081), ("beta", 19082)):
            definition = dict(port=port, workspace=str(hub.home), launch_command=["fixture"],
                              spec={"name": name.title()}, input_schema={"type": "object"})
            hub.db.execute("INSERT INTO service_defs VALUES(?,?,1)", (name, json.dumps(definition)))
    for name in ("llama-cpp", "storylight", "comfyui", "opencode", "alpha", "beta"):
        hub.setting("service_last_started:" + name, 1700000000)
    hub.setting("context_size", 8192)
    registration = hub.home / "learning-service.json"
    registration.write_text(json.dumps(dict(home=str(hub.home), source="fixture", version="v2")))
    hub.learning_service = service_learning.Service(registration)
    return project, run


class DashboardTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        hub = self.hub = Hub(Path(home))
        hub.source_checkout = Path(__file__).resolve().parents[1]
        self.addCleanup(hub.db.close)
        self.project, self.run_id = seed(hub)
        hub.comfyui = service_comfyui.Service(hub)
        server = self.server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        server.hub = hub
        server.key, server.client = "fixture-operator", "fixture-inference"
        server.queue = Queue(hub.service)
        server.queue.items.append(dict(id="request", model="fixture", state="queued"))
        server.opencode = OpenCode(hub, server.server_port, server.client, {})
        server.opencode.binary = None
        self.base = f"http://127.0.0.1:{server.server_port}"
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

    def request(self, path, data=None, *, key="fixture-operator", origin=None, code=200):
        headers = {"Authorization": "Bearer " + key} if key else {}
        if origin:
            headers["Origin"] = origin
        body = json.dumps(data).encode() if data is not None else None
        try:
            response = urlopen(Request(self.base + "/api/v1/" + path, body, headers), timeout=5)
        except HTTPError as error:
            response = error
        with response:
            result = json.load(response)
            self.assertEqual(response.status, code, path)
            return result

    def test_access_shape_and_unchanged_cursor(self):
        with urlopen(self.base, timeout=5) as response:
            self.assertIn(b'app.js', response.read())
        for route in ("state", "updates"):
            for key in ("", self.server.client):
                self.request(route, key=key, code=401)
            self.request(route, origin="http://other.invalid", code=403)
        with patch("subprocess.run", side_effect=FileNotFoundError("/private/secret")):
            snapshot = self.request("state")
            cursor = snapshot.pop("cursor")
            for suffix in ("", "?after=stale"):
                update = self.request("updates" + suffix)
                self.assertEqual(update["cursor"], cursor)
                self.assertEqual(update["state"].keys(), snapshot.keys())
            self.assertEqual(self.request("updates?after=" + cursor), dict(cursor=cursor, state=None))
        self.assertIsNone(snapshot["service"]["pid"])
        self.assertEqual(snapshot["service"]["context_size"], 8192)
        self.assertEqual(snapshot["learning"]["version"], "v2")
        self.assertNotIn("/private/secret", json.dumps(snapshot))
        for item in [snapshot[k] for k in ("service", "storylight", "comfyui", "opencode", "learning")] + \
                snapshot["applications"] + snapshot["managed_services"]:
            self.assertEqual(item["state"], "unavailable")
            self.assertTrue(item["reason"])
            if "last_started" in item:
                self.assertEqual(item["last_started"], 1700000000)

    def test_saved_work_and_read_paths(self):
        with (patch("ki.service.output", return_value=""), patch("ki.service_storylight.output", return_value=""),
              patch("ki.service.identity", return_value="fixture"), patch("ki.service_storylight.identity", return_value="fixture"),
              patch("ki.service_builder.output", return_value=""),
              patch("ki.service_comfyui.launchctl", return_value=subprocess.CompletedProcess([], 0, "loaded")),
              patch("ki.service_learning.launchctl", return_value=subprocess.CompletedProcess([], 0, "loaded"))):
            before = self.request("state")
        self.hub.service.at = self.hub.storylight.at = 0
        with patch("subprocess.run", side_effect=PermissionError("/private/secret")):
            after = self.request("state")
        for key in ("tools", "runs", "schedules", "suites", "queue", "models", "endpoint"):
            self.assertTrue(before[key])
            self.assertEqual(after[key], before[key])
        self.assertEqual(after["endpoint"], self.base + "/v1")
        for old, new in zip(before["managed_services"], after["managed_services"], strict=True):
            self.assertEqual(old["state"], "stopped")
            self.assertEqual(new["state"], "unavailable")
            for key in ("id", "port", "version", "versions", "workspace", "spec", "workflow",
                        "input_schema", "output_schema", "last_started"):
                self.assertEqual(old[key], new[key])
        self.assertEqual(self.request("creator/projects/" + self.project)["title"], "Fixture project")
        library = self.request("changes")["library"]
        spec = next(item for item in library if item["project"] == self.project)
        self.assertEqual(self.request("changes/library/" + spec["id"])["markdown"], "# Saved outline")
        self.assertIn(1, self.request("tools/sum-values")["versions"])
        self.assertFalse(after["schedules"][0]["definition"]["enabled"])
        self.assertEqual(self.request("runs/" + self.run_id)["result"], {"total": 5})

    def test_sibling_isolation_and_recovery(self):
        process = Mock(pid=72)
        process.poll.return_value = None
        self.hub.managed_service_processes["beta"] = process
        def listen(port):
            if port == 19081:
                raise subprocess.TimeoutExpired("/private/secret", 4)
            return dict(pid=72, owner="fixture", address=f"127.0.0.1:{port}")
        with (patch("ki.service_builder._listener", side_effect=listen) as listener,
              patch("ki.service_builder._health", return_value=True),
              patch("ki.service_builder._can_launch", return_value=True),
              patch("subprocess.run", side_effect=PermissionError("secret"))):
            snapshot = self.request("state")
            alpha, beta = snapshot["managed_services"]
            self.assertEqual(alpha["reason"], "Host check timed out.")
            self.assertEqual(beta["state"], "ready")
            self.assertTrue(beta["owned"])
            self.assertNotIn("secret", json.dumps(snapshot))
            route = "updates?after=" + snapshot["cursor"]
            self.assertIsNone(self.request(route)["state"])
            listener.side_effect = lambda port: listen(port) if port == 19082 else dict(pid=None, owner="", address="")
            update = self.request(route)
            self.assertNotEqual(update["cursor"], snapshot["cursor"])
            self.assertEqual(update["state"]["managed_services"][0]["state"], "stopped")
            self.assertEqual(update["state"]["managed_services"][1], beta)
        process.terminate.assert_not_called()

    def test_programming_and_database_errors_propagate(self):
        with patch("ki.service_builder._listener", side_effect=RuntimeError("bug")):
            with self.assertRaisesRegex(RuntimeError, "bug"):
                service_builder.managed_services(self.hub)
        with patch.object(self.hub, "config", side_effect=sqlite3.OperationalError("database")):
            with self.assertRaises(sqlite3.OperationalError):
                self.hub.service.status(True)

    def test_rejected_actions_and_read_only_gets(self):
        process = Mock(pid=73)
        process.poll.return_value = None
        self.hub.managed_service_processes["alpha"] = process
        self.hub.setting("instance", dict(pid=73, token="old", kind="managed"))
        with patch("ki.service.output", return_value=""), patch("ki.service.identity", return_value="fixture"):
            self.assertEqual(self.hub.service.status(True)["state"], "failed")
        with (patch("subprocess.run", side_effect=PermissionError("/private/secret")) as read,
              patch("subprocess.Popen") as launch, patch("os.kill") as signal,
              patch.object(self.hub, "setting") as save):
            for route, actions in (("service", "start stop restart reuse takeover auto"),
                                   ("storylight", "start stop restart"), ("comfyui", "start stop"),
                                   ("learning-lifecycle", "start stop restart"), ("chat", "start stop")):
                for action in actions.split():
                    result = self.request(f"{route}/{action}", {"pid": 73, "token": "old"}, code=400)
                    self.assertNotIn("secret", result["error"])
            for action in ("start", "stop", "restart"):
                self.request("services/lifecycle", dict(id="alpha", action=action), code=400)
            self.request("state")
            self.request("updates")
            self.server.desktop = Desktop(self.hub, self.server.opencode)
            with patch.object(self.server.desktop, "preflight") as preflight:
                self.request("service/start", {}, code=400)
                preflight.assert_not_called()
            for call in read.call_args_list:
                command = call.args[0]
                self.assertTrue(command[0] in ("/bin/ps", "/usr/sbin/lsof")
                                or command[:2] == ["/bin/launchctl", "print"])
            launch.assert_not_called()
            signal.assert_not_called()
            save.assert_not_called()
            process.terminate.assert_not_called()
            process.kill.assert_not_called()

    def test_generated_foreign_listener_and_missing_sandbox(self):
        process = Mock(pid=73)
        process.poll.return_value = None
        self.hub.managed_service_processes["alpha"] = process
        with (patch("subprocess.Popen") as launch, patch("ki.service_builder._listener") as listener,
              patch("ki.service_builder._can_launch", return_value=False)):
            listener.return_value = dict(pid=99, address="127.0.0.1:19081", owner="other")
            for action in ("stop", "restart", "start"):
                error = self.request("services/lifecycle", dict(id="alpha", action=action), code=400)
                self.assertIn("not owned", error["error"])
            listener.return_value = dict(pid=None, address="", owner="")
            self.assertFalse(service_builder.managed_service(self.hub, "beta")["can_launch"])
            for name, action in (("alpha", "restart"), ("beta", "start")):
                error = self.request("services/lifecycle", dict(id=name, action=action), code=400)
                self.assertIn("sandbox", error["error"])
            launch.assert_not_called()
            process.terminate.assert_not_called()

    def test_command_outcomes(self):
        with patch("subprocess.run") as run:
            for code, out, err in ((2, "", ""), (1, "", "/private/secret"), (0, "invalid", ""),
                                   (0, "p1\nn*:19081\np2\nn*:19081", ""), (0, "", "")):
                run.return_value = subprocess.CompletedProcess([], code, out, err)
                item = service_builder.managed_service(self.hub, "alpha")
                self.assertEqual(item["state"], "unavailable")
                self.assertNotIn("secret", item["reason"])
            run.return_value = subprocess.CompletedProcess([], 1, "", "")
            self.assertIsNone(service_builder._listener(19081)["pid"])
            run.return_value = subprocess.CompletedProcess([], 1, "", "denied")
            self.assertEqual(self.hub.comfyui.status()["state"], "unavailable")
            self.assertEqual(service.development_apps()[0]["state"], "unavailable")

    def test_identity_required_before_launch_and_signal(self):
        with (patch("ki.service.output", return_value=""),
              patch("ki.service_storylight.output", return_value=""),
              patch("ki.service.identity", side_effect=PermissionError("secret")),
              patch("ki.service_storylight.identity", side_effect=PermissionError("secret")),
              patch("subprocess.Popen") as launch):
            for route in ("service/start", "storylight/start"):
                self.assertEqual(self.request(route, {}, code=400)["error"], "Host access denied.")
            launch.assert_not_called()
        self.hub.setting("instance", dict(pid=73, token="old", kind="managed"))
        with (patch("ki.service.output", return_value="p73\ncfixture\nn*:18080"),
              patch("ki.service.identity", side_effect=["old", "replaced"]), patch("os.kill") as signal):
            self.request("service/stop", {}, code=400)
            signal.assert_not_called()

    def test_launch_agent_readiness_and_conflict(self):
        self.hub.comfyui.plist = self.hub.home / "fixture.plist"
        self.hub.comfyui.plist.touch()
        with (patch("subprocess.run") as run, patch("ki.service_comfyui.HTTP.open") as health):
            run.side_effect = [subprocess.CompletedProcess([], 113, "", "Could not find service"),
                               subprocess.CompletedProcess([], 1, "", "")]
            self.assertEqual(self.hub.comfyui.status()["state"], "stopped")
            agent = subprocess.CompletedProcess([], 0, "pid = 73", "")
            listener = subprocess.CompletedProcess([], 0, "p73\ncfixture\nn127.0.0.1:8188", "")
            run.side_effect = [agent, listener, agent, listener]
            health.return_value.__enter__.return_value.status = 200
            self.assertEqual(self.hub.comfyui.status()["state"], "ready")
            health.side_effect = ConnectionRefusedError()
            self.assertEqual(self.hub.comfyui.status()["state"], "unhealthy")
            run.side_effect = [subprocess.CompletedProcess([], 0, "pid = 74", ""), listener]
            self.request("comfyui/stop", {}, code=400)
            self.assertTrue(all(call.args[0][1] == "print" for call in run.call_args_list
                                if call.args[0][0] == "/bin/launchctl"))

    def test_probe_lost_during_generated_readiness(self):
        vacant = dict(pid=None, address="", owner="")
        with (patch("ki.service_builder._listener", side_effect=[vacant, PermissionError("secret")]),
              patch("ki.service_builder._can_launch", return_value=True),
              patch("subprocess.Popen") as launch):
            launch.return_value.poll.return_value = None
            error = self.request("services/lifecycle", dict(id="alpha", action="start"), code=400)
            self.assertEqual(error["error"], "Host access denied.")
            self.assertEqual(launch.call_args.args[0][:2], ["/usr/bin/sandbox-exec", "-p"])
            launch.return_value.terminate.assert_called_once_with()
            self.assertNotIn("alpha", self.hub.managed_service_processes)
            self.assertNotIn("alpha", self.hub.managed_service_logs)

    def desktop_fixture(self):
        # Exercise the installed Desktop route without using the real project config.
        self.hub.source_checkout = self.hub.home
        opencode = Mock()
        opencode.status.return_value = {"state": "stopped"}
        opencode._request.return_value = []
        desktop = self.server.desktop = Desktop(self.hub, opencode)
        desktop.path.write_text(json.dumps({"provider": {"ki-local": {"options": {
            "baseURL": "http://127.0.0.1:18765/v1"}}}}))
        self.enterContext(patch.dict(service.models, {"fixture": self.hub.home / "unused"}, clear=True))
        current = dict(state="external", model="fixture", active_context=8192, native_context=8192,
                       context_size=8192, pid=43, token="current", ownership="external", selected="fixture")
        self.enterContext(patch.object(self.hub.service, "status", return_value=current))
        self.enterContext(patch.object(desktop, "sync"))
        return desktop, current

    def assert_desktop_rejected(self, operation, data, error):
        desktop, _ = self.desktop_fixture()
        with (patch.object(self.hub, "setting") as save, patch("os.kill") as signal,
              patch("subprocess.Popen") as launch):
            result = self.request("service/" + operation, data, code=400)
            self.assertEqual(result["error"], error)
            save.assert_not_called()
            signal.assert_not_called()
            launch.assert_not_called()
            desktop.server.start.assert_not_called()
            desktop.server._request.assert_not_called()
            desktop.sync.assert_not_called()

    def test_desktop_stale_reuse(self):
        self.assert_desktop_rejected("reuse", dict(pid=43, token="stale"), "Instance changed or incompatible")

    def test_desktop_stale_takeover(self):
        self.assert_desktop_rejected("takeover", dict(pid=43, token="stale"), "Instance changed or incompatible")

    def test_desktop_busy_reuse(self):
        self.server.queue.items.append(dict(state="running"))
        self.assert_desktop_rejected("reuse", dict(pid=43, token="current"), "Wait for active inference to finish.")

    def test_desktop_occupied_start(self):
        self.assert_desktop_rejected("start", {}, "Port 18080 is occupied. Inspect the listener before reuse or takeover.")

    def test_desktop_rechecks_after_preflight(self):
        desktop, current = self.desktop_fixture()
        data = dict(pid=43, token="current")
        with patch.object(self.hub, "setting") as save:
            desktop.server.start.side_effect = lambda: current.update(token="replaced")
            self.assertEqual(self.request("service/reuse", data, code=400)["error"],
                             "Instance changed or incompatible")
            current.update(token="current")
            desktop.server.start.side_effect = lambda: self.server.queue.items.append(dict(state="running"))
            self.assertEqual(self.request("service/reuse", data, code=400)["error"],
                             "Wait for active inference to finish.")
            save.assert_not_called()
            desktop.sync.assert_not_called()

    def test_desktop_valid_reuse(self):
        desktop, _ = self.desktop_fixture()
        self.request("service/reuse", dict(pid=43, token="current"))
        desktop.server.start.assert_called_once_with()
        self.assertEqual(self.hub.config("instance", {})["kind"], "reused")
        desktop.sync.assert_called_once_with("fixture", 2048, wait=True)
