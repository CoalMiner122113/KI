"""SV-01, SV-04. Temporary KI listener with no live service controls."""

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ki.engine import Hub
from ki.server import Handler, Queue, configure_savour


class SavourHubTests(unittest.TestCase):
    def setUp(self):
        hub = self.hub = Hub(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(hub.db.close)
        hub.service = hub.storylight = hub.comfyui = Mock()
        hub.service.status.return_value = {"state": "unavailable"}
        self.enterContext(patch("ki.server.development_apps", return_value=[]))
        self.enterContext(patch("ki.server.models", {}))
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        server.hub, server.queue = hub, Queue(hub.service)
        server.key, server.client = "fixture-operator", "fixture-client"
        self.base = f"http://127.0.0.1:{server.server_port}/api/v1/"
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)

    def request(self, path, *, code=200, key="fixture-operator", post=True, **headers):
        if key:
            headers["Authorization"] = "Bearer " + key
        request = Request(self.base + path, b"{}" if post else None, headers)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.status, code, path)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            return json.load(response)

    def test_unregistered_has_no_release_or_controls(self):
        configure_savour(self.hub)
        self.assertIsNone(self.request("state", post=False)["savour"])
        self.request("savour/open", code=404)
        self.request("savour-lifecycle/start", code=404)

    def test_broken_registration_leaves_hub_available(self):
        (self.hub.home / "savour-service.json").write_text("broken fixture")
        configure_savour(self.hub)
        status = self.request("state", post=False)["savour"]
        self.assertEqual(status["state"], "unavailable")
        self.assertNotIn("version", status)
        self.request("savour/open", code=404)
        self.request("savour-lifecycle/start", code=404)

    def test_handoff_and_lifecycle_require_local_operator(self):
        service = self.hub.savour_service = Mock()
        service.status.return_value = dict(state="ready", owned=True, port=18770, version=1)
        service.action.return_value = dict(state="starting")
        service.handoff.return_value = {"url": "http://127.0.0.1:18770/#key=fixture-launch"}
        self.assertEqual(self.request("state", post=False)["savour"], service.status.return_value)
        for path in ("savour/open", "savour-lifecycle/start", "savour-lifecycle/restart", "savour-lifecycle/stop"):
            self.request(path, key=None, code=401)
            self.request(path, key="fixture-client", code=401)
            self.request(path, Origin="https://other.invalid", code=403)
            self.request(path, post=False, code=404)
        service.handoff.assert_not_called()
        service.action.assert_not_called()
        self.assertEqual(self.request("savour/open"), service.handoff.return_value)
        service.handoff.assert_called_once_with()
        for action in ("start", "restart", "stop"):
            self.request("savour-lifecycle/" + action)
        self.assertEqual(service.action.call_args_list, [call("start"), call("restart"), call("stop")])
