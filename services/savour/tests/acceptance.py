"""Exercise the built service with a private home. Run from the KI checkout."""

from concurrent.futures import ThreadPoolExecutor
import contextlib
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import io
import os
from pathlib import Path
import plistlib
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from ki import service_savour as adapter
from ki.engine import Hub
from ki.server import Handler, Queue
from services.savour.install import install
from services.savour import mcp_stdio


ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "services/savour"
DEVICE = "/savour-device/v1/"


class Clients(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.record = install(self.root, ROOT, "a" * 40, shutil.which("node"), APP / "dist")
        self.service = adapter.Service(self.record)
        self.home = self.service.home
        self.service.plist = self.root / "Library/LaunchAgents/local.ki.savour.plist"
        self.start()
        self.addCleanup(self.stop)
        self.cookie = self.login()

    def start(self):
        self.child = subprocess.Popen([self.service.release["node"],
            str(self.home / "releases" / ("a" * 40) / "server.mjs"), "--home", str(self.home), "--port", "0"],
            stdout=subprocess.PIPE, text=True)
        self.port = int(self.child.stdout.readline().strip().split(":")[-1])
        self.url = f"http://127.0.0.1:{self.port}"

    def stop(self):
        self.child.terminate()
        self.child.wait(timeout=8)
        self.child.stdout.close()

    def login(self):
        with patch.object(adapter, "PORT", self.port), patch.object(self.service, "status", return_value={"state": "ready"}):
            url = self.service.handoff()["url"]
        ticket = dict(key=url.split("#key=")[1])
        _, headers = self.request("/api/session", ticket)
        self.request("/api/session", ticket, code=401)
        return headers["Set-Cookie"].split(";")[0]

    def request(self, path, data=None, *, code=200, token=None, admin=False, **headers):
        if token:
            headers["Authorization"] = "Bearer " + token
        if admin:
            headers["Cookie"] = self.cookie
        if data is not None and not isinstance(data, bytes):
            data = json.dumps(data)
            headers["Content-Type"] = "application/json"
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET" if data is None else "POST", path, data, headers)
            res = conn.getresponse()
            self.assertEqual(res.status, code, path)
            self.assertIn("no-store", res.headers["Cache-Control"])
            content = res.read()
            return (json.loads(content) if res.headers["Content-Type"] == "application/json" else content), res.headers
        finally:
            conn.close()

    def admin(self, route, data=None, code=200):
        return self.request("/api/" + route, data, code=code, admin=True)[0]

    def enroll(self, scope):
        if scope == "phone":
            self.admin("connections", dict(action="host", host="mac.example.ts.net"))
        result = self.admin("connections", dict(action="enroll", scope=scope, label="fixture"))
        return result["token"], result["enrollments"][0]["id"]

    def rpc(self, method, **params):
        msg = dict(jsonrpc="2.0", id=5, method=method, params=params)
        data, _ = self.request("/mcp", msg, token=self.mcp)
        self.assertEqual(data["id"], 5)
        return data

    def call(self, name, **args):
        res = self.rpc("tools/call", name=name, arguments=args)["result"]
        self.assertFalse(res.get("isError"))
        return json.loads(res["content"][0]["text"])

    def test_shared_recipe_and_restart(self):
        self.mcp, _ = self.enroll("mcp")
        phone, _ = self.enroll("phone")
        self.assertEqual(self.rpc("initialize", protocolVersion="2025-06-18")["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", self.rpc("server/discover")["result"]["capabilities"])
        self.request("/mcp", dict(jsonrpc="2.0", method="notifications/initialized"), token=self.mcp, code=202)
        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, {"list_recipes", "get_recipe", "list_cookbooks", "get_serving_defaults"})
        self.assertTrue(all(t["annotations"]["readOnlyHint"] and t["inputSchema"]["type"] == "object" for t in tools))
        for name in ("create_recipe", "update_recipe", "delete_recipe", "remove_samples", "set_serving_defaults", "toString"):
            self.assertEqual(self.rpc("tools/call", name=name, arguments={})["error"]["code"], -32602)
        self.assertTrue(self.rpc("tools/call", name="get_recipe", arguments={"id": "chicken", "servings": -3})["result"]["isError"])
        original = self.admin("library")
        self.assertEqual(len(original["recipes"]), 12)
        self.request("/api/library", admin=True, code=204, **{"X-Library-Revision": original["revision"]})
        self.assertEqual(original["defaults"], self.call("get_serving_defaults"))
        cookbook = self.call("list_cookbooks")[0]["id"]
        values = dict(title="Café au lait", meal="Breakfast", health="Balanced", baseServings=2,
                      steps=["Stir."], tags=["Test"], cookMinutes=5, cookbookIds=[cookbook],
                      ingredients=[dict(amount=1.5, unit="cups", name="milk"), dict(name="nutmeg", amount=None)])
        edit = dict(revision=original["revision"], name="create_recipe", arguments=values)
        saved = self.admin("library", edit)
        self.admin("library", edit, code=409)
        item = saved["recipes"][0]
        found = self.call("list_recipes", query="cafe milk", cookbookId=cookbook, maxMinutes=6)
        self.assertEqual(found["total"], 1)
        self.assertEqual(found["recipes"][0]["id"], item["id"])
        scaled = self.call("get_recipe", id=item["id"], servings=3)
        self.assertEqual([i["amount"] for i in scaled["scaledIngredients"]], [2.25, None])
        self.assertEqual(scaled["ingredients"], item["ingredients"])
        snapshot, _ = self.request(DEVICE + "library", token=phone, Host="mac.example.ts.net")
        self.assertEqual(snapshot["recipes"][0], item)
        self.assertEqual(snapshot["format"], 1)
        self.stop()
        self.start()
        self.assertEqual(self.request(DEVICE + "library", token=phone)[0], snapshot)
        self.assertEqual(self.call("get_recipe", id=item["id"])["steps"], ["Stir."])
        self.request(DEVICE + "photos/chicken", token=phone, code=409, **{"X-Savour-Photo": "/recipes/salad.webp"})
        picture, _ = self.request(DEVICE + "photos/chicken", token=phone, **{"X-Savour-Photo": "/recipes/chicken.webp"})
        self.assertTrue(picture.startswith(b"RIFF"))
        if os.environ.get("SAVOUR_SWIFT_QA"):
            subprocess.run([ROOT / "ios/SavourCompanion/QA/check.sh", "--service", self.url],
                           input=phone + "\n", text=True, check=True, timeout=90)
        def concurrent(favorite):
            conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                req = dict(revision=saved["revision"], name="update_recipe", arguments=dict(id=item["id"], favorite=favorite))
                conn.request("POST", "/api/library", json.dumps(req), {"Cookie": self.cookie, "Content-Type": "application/json"})
                return conn.getresponse().status
            finally:
                conn.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(concurrent, [True, False])), [200, 409])

    def test_boundaries_and_expiry(self):
        phone, phone_id = self.enroll("phone")
        mcp, mcp_id = self.enroll("mcp")
        self.admin("connections", dict(action="host", host="public.example.org"), 400)
        self.admin("connections", dict(action="enroll", scope="browser", label="x"), 400)
        self.request("/api/library", admin=True, Origin="https://evil.invalid", code=403)
        self.request("/api/session", {}, Origin="null", code=403)
        self.request("/api/library", admin=True, Host="mac.example.ts.net", code=403)
        self.request(DEVICE + "library", token=phone, Host="unknown.example.ts.net", code=403)
        self.request(DEVICE + "library", token=phone, Origin=self.url, code=403)
        self.request(DEVICE + "library", {}, token=phone, code=405)
        self.request("/mcp", {}, token=mcp, Origin=self.url, code=403)
        self.request("/mcp", {}, admin=True, code=401)
        self.request(DEVICE + "library", admin=True, code=401)
        self.request("/mcp", {}, token=phone, code=401)
        self.request(DEVICE + "library", token=mcp, code=401)
        for token in (None, phone, mcp):
            for path in ("library", "connections", "photos"):
                self.request("/api/" + path, {}, token=token, code=401)
            self.assertFalse(token and token in json.dumps(self.admin("connections")))
        self.admin("connections", dict(action="revoke", id=phone_id))
        self.request(DEVICE + "library", token=phone, code=401)
        self.request("/mcp", dict(jsonrpc="2.0", id=1, method="ping"), token=mcp)
        self.admin("connections", dict(action="revoke", id=mcp_id))
        self.request("/mcp", {}, token=mcp, code=401)
        phone, _ = self.enroll("phone")
        mcp, _ = self.enroll("mcp")
        db = sqlite3.connect(self.home / "savour.sqlite")
        self.addCleanup(db.close)
        with db:
            db.execute("UPDATE enrollments SET expires=0")
        self.request(DEVICE + "library", token=phone, code=401)
        self.request("/mcp", {}, token=mcp, code=401)
        self.request("/api/library", admin=True, code=401)
        self.request("/mcp", {}, code=401)
        self.request(DEVICE + "library", code=401)

    def test_stdio(self):
        mcp, _ = self.enroll("mcp")
        token_file = self.root / "mcp.key"
        setup = ["mcp_stdio.py", "--setup", "--token-file", str(token_file), "--port", str(self.port)]
        with patch.object(sys, "argv", setup), patch.object(mcp_stdio, "getpass", return_value=mcp), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            mcp_stdio.main()
        self.assertTrue(mcp not in output.getvalue())
        self.assertEqual(token_file.stat().st_mode & 0o777, 0o600)
        config = json.loads(output.getvalue())
        command = config["mcp"]["savour"]["command"]
        messages = [
            dict(id=1, method="initialize"),
            dict(method="notifications/initialized"),
            dict(id=2, method="tools/list"),
            dict(id=3, method="tools/call", params=dict(name="get_recipe", arguments=dict(id="chicken"))),
        ]
        lines = "".join(json.dumps(dict(jsonrpc="2.0", **msg)) + "\n" for msg in messages)
        result = subprocess.run(command, text=True, input=lines, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(mcp not in result.stdout + result.stderr)
        replies = list(map(json.loads, result.stdout.splitlines()))
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])
        self.assertEqual(len(replies[1]["result"]["tools"]), 4)
        self.assertIn("Lemon Herb Chicken", replies[2]["result"]["content"][0]["text"])
        if os.environ.get("SAVOUR_OPENCODE_QA"):
            # KI uses OpenCode 1.x. Run against a clean home, config, DB and project.
            folder = self.root / "project"
            folder.mkdir()
            (folder / "opencode.json").write_text(json.dumps(config))
            env = dict(PATH=os.environ["PATH"], HOME=str(self.root),
                       OPENCODE_DISABLE_AUTOUPDATE="true", OPENCODE_DISABLE_MODELS_FETCH="true")
            for name in ("CONFIG", "DATA", "STATE", "CACHE"):
                env[f"XDG_{name}_HOME"] = str(self.root / name)
            check = subprocess.run([os.environ["SAVOUR_OPENCODE_QA"], "mcp", "list"], env=env, cwd=folder,
                                   text=True, capture_output=True, timeout=30)
            output = check.stdout + check.stderr
            self.assertEqual(check.returncode, 0)
            self.assertTrue("savour" in output and "connected" in output
                            and "disconnected" not in output and "failed" not in output)
        token_file.chmod(0o644)
        self.assertNotEqual(subprocess.run(command, capture_output=True, input=b"").returncode, 0)

    @unittest.skipUnless(os.environ.get("SAVOUR_BROWSER_QA"), "Requires Playwright and Chromium")
    def test_ki_handoff(self):
        hub = Hub(self.root / "hub")
        self.addCleanup(hub.db.close)
        hub.service = hub.storylight = hub.comfyui = Mock()
        hub.service.status.return_value = {"state": "unavailable"}
        self.enterContext(patch("ki.server.development_apps", return_value=[]))
        self.enterContext(patch("ki.server.models", {}))
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        server.hub, server.queue = hub, Queue(hub.service)
        server.key, server.client = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        def browser(mode):
            subprocess.run(["node", APP / "tests/handoff.cjs", str(server.server_port), mode],
                           input=server.key, text=True, check=True, timeout=40)
        browser("setup")
        hub.savour_service = self.service
        # Substitute launchd only. Verify the actual listener PID, readiness and handoff.
        job = plistlib.loads(self.service.plist.read_bytes())
        argv = job["ProgramArguments"]
        argv[argv.index("--port") + 1] = str(self.port)
        self.service.plist.write_bytes(plistlib.dumps(job))
        listing = f"path = {self.service.plist}\npid = {self.child.pid}\n"
        with patch.object(adapter, "PORT", self.port), patch.object(adapter, "launchctl",
                return_value=subprocess.CompletedProcess([], 0, listing, "")):
            self.assertEqual(self.service.status()["state"], "ready")
            browser("open")
