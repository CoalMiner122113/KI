import io
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

from ki import inference, runtime_catalog as catalog, server, service, eval_runtime
from ki.engine import Hub


class UnslothTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "Models"
        folder = self.root / "Unsloth" / "bundle"
        folder.mkdir(parents=True)
        self.first = folder / "DeepSeek-V4-Flash-0731-UD-IQ3_XXS-00001-of-00002.gguf"
        self.second = folder / self.first.name.replace("00001","00002")
        self.old = self.root / "Qwen4.gguf"
        self.qwen = folder.parent / "Qwen4-35B-A3B-UD-Q4_K_M.gguf"
        for file in (self.first,self.second,self.old,self.qwen,folder/"dspark-Draft.gguf",folder/"mmproj-vision.gguf"):
            file.write_bytes(b"GGUF")
        self.exe = self.home / "llama-server"
        self.exe.touch(mode=0o755)
        self.hub = Hub(self.home / "hub")
        self.addCleanup(self.hub.db.close)
        for context in [patch.object(service,"root",self.root), patch.dict(service.models,{},clear=True),
                        patch.object(catalog,"UNSLOTH",self.exe),patch.object(catalog,"UNSLOTH_ROOT",folder.parent)]:
            context.start()
            self.addCleanup(context.stop)
        catalog.discover(service.models,self.root)
        self.model = "unsloth-deepseek-v4-flash-0731-ud-iq3_xxs"

    def test_separate_inventory_and_validation(self):
        self.assertEqual(set(service.models),{"qwen4","unsloth-qwen4-35b-a3b-ud-q4_k_m",self.model})
        self.assertEqual(catalog.runtime(self.old),"ki")
        self.assertEqual(catalog.runtime(self.qwen),"unsloth")
        self.assertEqual(service.executable(self.qwen),self.exe)
        self.assertEqual(eval_runtime.fingerprint(self.model)["weight_bytes"],8)
        self.assertEqual(eval_runtime.fingerprint(self.model)["runtime"],"unsloth")
        manifest=self.first.parent/"verification.json"
        manifest.write_text(json.dumps(dict(files=[dict(file=f.name,bytes=4) for f in (self.first,self.second)])))
        self.assertTrue(catalog.complete(self.first,self.root))
        self.second.write_bytes(b'BAD!')
        self.assertFalse(catalog.complete(self.first,self.root))
        self.second.write_bytes(b'GGUFx')
        self.assertFalse(catalog.complete(self.first,self.root))
        self.second.write_bytes(b'GGUF')
        manifest.write_text(json.dumps(dict(files=[dict(file=self.first.name,bytes=4)])))
        self.assertFalse(catalog.complete(self.first,self.root))
        manifest.write_text("invalid")
        self.assertFalse(catalog.complete(self.first,self.root))
        manifest.unlink()
        self.second.unlink()
        self.assertFalse(catalog.complete(self.first,self.root))

    def test_flash_1214_uses_disk_backed_weights(self):
        file = self.qwen.parent / "DeepSeek-V4.1-Flash-1214-UD-IQ3_XXS.gguf"
        file.write_bytes(b"GGUF")
        catalog.discover(service.models, self.root)
        model = "unsloth-deepseek-v4-1-flash-1214-ud-iq3_xxs"
        args = service.command(model, 131072, requested="unsloth")
        for flag, value in [("--model", str(file)), ("--ctx-size", "131072"),
                            ("--load-mode", "mmap"), ("--lazy-mode", "on"),
                            ("--override-tensor", "per_layer_token_embd.weight=CPU"),
                            ("--moe-cache-mib", "81920"), ("--parallel", "1")]:
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertEqual(args[args.index("--timeout") + 1], "43200")
        self.assertEqual(service.inference_timeout(model, 900), 43200)
        self.assertEqual(service.inference_timeout(self.model, 900), 900)
        self.assertEqual(service.inference_timeout(None, 600), 600)
        self.assertIn("--cpu-moe", args)
        self.assertIn("--no-repack", args)
        self.assertNotIn("--cpu-moe", service.command(self.model, 65536))
        archived = self.root / ".retired" / "backup.gguf"
        archived.parent.mkdir()
        archived.write_bytes(b"GGUF")
        self.assertFalse(catalog.complete(archived, self.root))

    def test_launch_and_preflight(self):
        qwen=service.command("unsloth-qwen4-35b-a3b-ud-q4_k_m",65536,requested="unsloth")
        self.assertEqual(qwen[qwen.index("--min-p")+1],"0.0")
        self.assertNotIn("--fit",qwen)
        args=service.command(self.model,65536,requested="unsloth")
        self.assertEqual(args[0],str(self.exe))
        for flag,value in [("--host","127.0.0.1"),("--model",str(self.first)),("--ctx-size","65536"),
                           ("--parallel","1"),("--alias",self.model),("--cache-ram","0"),("--top-p","0.95")]:
            self.assertEqual(args[args.index(flag)+1],value)
        svc=service.Service(self.hub)
        svc.status=Mock(return_value=dict(state="ready",context_size=96000,selected="qwen4",
                                          runtime="ki",pid=100,token="managed",ownership="managed"))
        with patch.object(service.os,"kill") as kill:
            with self.assertRaises(ValueError):
                svc.action("restart",dict(model=self.model,runtime="ki"))
            self.exe.unlink()
            with self.assertRaises(ValueError):
                svc.action("restart",dict(model=self.model,runtime="unsloth"))
            kill.assert_not_called()

    def test_local_profile_identity_and_tokenization(self):
        profile=dict(id=str(uuid.uuid4()),revision=0,runtime="unsloth",name="Flash",model=self.model,
                     context=65536,output=16384,temperature=1,top_p=.95)
        self.assertEqual(inference.save(self.hub,profile)["key_env"],"KI_CLIENT_KEY")
        with self.assertRaises(ValueError):
            inference.save(self.hub,dict(profile,model="qwen4"))
        self.hub.setting("instance",dict(pid=100,token="managed",kind="managed",runtime="unsloth",model=self.model))
        svc=service.Service(self.hub)
        with patch.object(service, "output",return_value="p100\ncllama-server\nn127.0.0.1:18080"), \
                patch.object(service,"identity",return_value="managed"),patch.object(service.http,"open") as get:
            for name in ("qwen4",self.model):
                get.return_value=io.BytesIO(json.dumps({"data":[{"id":name,"meta":{"n_ctx":65536}}]}).encode())
                state=svc.status(True)
                self.assertEqual(state["state"],"ready" if name==self.model else "unhealthy")
            self.assertEqual(state["active_context"],65536)
            self.assertEqual(state["runtime"],"unsloth")
        request=Mock(side_effect=[{"prompt":"abc"},{"tokens":[2,3]}])
        self.assertEqual(server.chat_tokens(profile,[],request),[2,3])
        self.assertEqual(request.call_args_list[0].args[0],"/apply-template")
