import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from ki.desktop import Desktop, write_profile
from ki.server import Queue


class DesktopTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        root = Path(home.name)
        repo = root / "platform" / "ki"
        repo.mkdir(parents=True)
        self.hub = SimpleNamespace(source_checkout=repo, service=Mock())
        self.server = Mock()
        self.server.status.return_value = {"state": "ready"}
        self.desktop = Desktop(self.hub, self.server)
        self.config = {"instructions": ["guide.md"], "permission": {"edit": "ask"},
                       "provider": {"ki-local": {"models": {}, "options": {
                           "baseURL": "http://127.0.0.1:18765/v1", "apiKey": "{env:TEST}"}}}}
        self.desktop.path.write_text(json.dumps(self.config))
        self.link = root / "opencode.json"
        self.link.symlink_to(self.desktop.path)

    def test_shared_profile_keeps_permissions_and_credentials(self):
        write_profile(self.desktop.path, "old-model", 65536, 4096)
        write_profile(self.desktop.path, "model-a", 32768, 2048)
        current = json.loads(self.link.read_text())
        self.assertTrue(self.link.is_symlink())
        self.assertEqual(current["instructions"], ["guide.md"])
        self.assertEqual(current["permission"], {"edit": "ask"})
        self.assertEqual(current["model"], current["small_model"])
        provider = current["provider"]["ki-local"]
        self.assertEqual(provider["whitelist"], ["model-a"])
        self.assertEqual(provider["options"]["apiKey"], "{env:TEST}")
        self.assertEqual(provider["models"]["model-a"]["limit"], {"context": 32768, "output": 2048})

    def test_no_restart_or_compaction_when_window_too_small(self):
        self.hub.service.status.return_value = {"context_size": 65536}
        self.hub.config = lambda key, default: default
        self.desktop.sessions = lambda: {"ses_fixture": self.desktop.folders[0]}
        self.server._request.return_value = [{"info": {"role": "assistant", "tokens":
            {"input": 20000, "output": 1024, "cache": {"read": 10000}}}}]
        with self.assertRaisesRegex(ValueError, "/compact"):
            self.desktop.change("restart", {"context_size": 32768}, Queue(self.hub.service))
        self.hub.service.action.assert_not_called()
        self.server._request.assert_called_once()
        self.assertEqual(json.loads(self.link.read_text()), self.config)

    def test_refuse_foreign_endpoint(self):
        self.config["provider"]["ki-local"]["options"]["baseURL"] = "https://example.org"
        self.desktop.path.write_text(json.dumps(self.config))
        with self.assertRaises(ValueError):
            write_profile(self.desktop.path, "model-b", 4096, 512)
        self.assertEqual(json.loads(self.link.read_text()), self.config)
