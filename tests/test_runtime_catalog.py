import io
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from ki import inference, runtime_catalog as catalog, server, service
from ki.engine import Hub


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "Models"
        folder = self.root / "DeepSeek-V4"
        folder.mkdir(parents=True)
        self.config = folder / "config.json"
        self.config.write_text(json.dumps(dict(model_type="deepseek_v4", quantization={"bits": 3},
                                               max_position_embeddings=65536)))
        for file in ("tokenizer.json", "tokenizer_config.json", "part.safetensors"):
            (folder / file).write_text("{}")
        (folder / "model.safetensors.index.json").write_text('{"weight_map":{"a":"part.safetensors"}}')
        self.gguf = self.root / "Qwen.gguf"
        self.gguf.write_bytes(b"GGUF")
        self.models = {"coder": self.gguf, "deepseek-v4": self.config}
        self.hub = Hub(self.home / "hub")
        self.addCleanup(self.hub.db.close)
        for change in (patch.object(service, "root", self.root),
                       patch.dict(service.models, self.models, clear=True),
                       patch.object(catalog, "RESOURCES", self.home / "Resources"),
                       patch.object(catalog, "OMLX", self.home / "omlx")):
            change.start()
            self.addCleanup(change.stop)

    def test_discovery(self):
        for name in ("mmproj.gguf", "partial-00001-of-00002.gguf", ".tmp.gguf"):
            (self.root / name).write_bytes(b"GGUF")
        inventory = {"coder": self.gguf}
        catalog.discover(inventory, self.root)
        self.assertEqual(inventory, self.models)
        self.assertEqual(service.describe("deepseek-v4", self.config)["runtime"], "omlx")
        (self.config.parent / "part.safetensors").unlink()
        self.assertFalse(service.describe("deepseek-v4", self.config)["available"])
        (self.root / "partial-00002-of-00002.gguf").write_bytes(b"GGUF")
        catalog.discover(inventory, self.root)
        self.assertEqual(set(inventory), {"coder", "deepseek-v4", "partial"})

    def test_invalid_switch_never_stops_service(self):
        svc = service.Service(self.hub)
        svc.status = Mock(return_value=dict(context_size=32768, selected="coder", state="ready",
                                            pid=100, ownership="managed", token="managed"))
        with patch.object(service.os, "kill") as stop:
            for runtime, model in [("omlx", "coder"), ("ki", "deepseek-v4"), ("omlx", "deepseek-v4")]:
                with self.assertRaises(ValueError):
                    svc.action("restart", {"runtime": runtime, "model": model})
            stop.assert_not_called()

    def test_bundle_and_pinned_settings(self):
        python = catalog.RESOURCES / "Python/cpython-3.11/bin/python3"
        python.parent.mkdir(parents=True)
        python.touch(mode=0o755)
        (catalog.RESOURCES / "omlx").mkdir()
        (catalog.RESOURCES / "omlx/cli.py").touch()
        with self.assertRaises(ValueError):
            service.command("deepseek-v4", 131072, home=self.home)
        args = service.command("deepseek-v4", 8192, home=self.home, requested="omlx", prepare=True)
        self.assertIn("omlx.cli", args)
        base = Path(args[args.index("--base-path") + 1])
        self.assertEqual((base / "models/deepseek-v4").resolve(), self.config.parent)
        options = json.loads((base / "model_settings.json").read_text())["models"]["deepseek-v4"]
        self.assertTrue(options["is_pinned"])
        self.assertEqual(options["max_context_window"], 8192)
        self.assertEqual(catalog.launch_environment(args[0])["PYTHONHOME"], str(python.parent.parent))

    def test_ready_only_for_loaded_model(self):
        self.hub.setting("instance", dict(runtime="omlx", model="deepseek-v4", token="managed",
                                          pid=100, kind="managed"))
        svc = service.Service(self.hub)
        with patch.object(service, "output", return_value="p100\ncomlx\nn127.0.0.1:18080"), \
                patch.object(service, "identity", return_value="managed"), patch.object(service.http, "open") as get:
            for loaded in (False, True):
                data = {"models": [dict(id="coder", loaded=True),
                                   dict(id="deepseek-v4", loaded=loaded, max_context_window=8192)]}
                get.return_value = io.BytesIO(json.dumps(data).encode())
                status = svc.status(True)
                self.assertEqual(status["state"], "ready" if loaded else "unhealthy")
                self.assertEqual(status["model"], "deepseek-v4" if loaded else "")
                self.assertEqual(status["active_context"], 8192 if loaded else None)
                self.assertTrue(get.call_args.args[0].endswith("/v1/models/status"))

    def test_managed_profile_and_tokenizer(self):
        data = dict(id=str(uuid.uuid4()), revision=0, name="Flash", runtime="omlx",
                    model="deepseek-v4", context=8192, output=2048, temperature=0.1, top_p=0.9)
        with self.assertRaises(ValueError):
            inference.save(self.hub, dict(data, runtime="ki"))
        profile = inference.save(self.hub, data)
        self.assertEqual(profile["key_env"], "KI_CLIENT_KEY")
        self.assertNotIn("endpoint", profile)
        request = Mock(return_value={"tokens": [123]})
        self.assertEqual(server.chat_tokens(profile, [], request), [123])
        request.assert_called_once_with("/tokenize", {"model": "deepseek-v4", "messages": []})
