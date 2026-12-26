import datetime as dt
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from ki.engine import Hub, next_time, profile
from ki.service import command


@contextmanager
def launcher_files():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        model = root / "qwen3-coder-next.gguf"
        model.write_bytes(b"GGUF")
        binary = root / "llama-server"
        binary.touch(mode=0o755)
        with patch.multiple(
            "ki.service", root=root, models={"qwen3-coder-next": model}, binary=binary
        ):
            yield binary, model


class HubTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.h = Hub(Path(self.temp.name))

    def tearDown(self):
        self.h.db.close()
        self.temp.cleanup()

    def submit(self, key=None, v=1):
        return self.h.submit("sum-values", v, {"values": [2, 3]}, key)

    def test_retry_and_recovery(self):
        rid = self.submit("a")
        self.assertEqual(rid, self.submit("a"))
        with self.h.db:
            self.h.db.execute("UPDATE runs SET state='running' WHERE id=?", (rid,))
        other = self.submit("b")
        recovered = Hub(self.h.home)
        states = {
            r["id"]: r["state"] for r in recovered.rows("SELECT id,state FROM runs")
        }
        self.assertEqual(states, {rid: "interrupted", other: "queued"})
        recovered.db.close()

    def test_version_pinning(self):
        original = self.h.definition("sum-values", 1)
        self.h.save("sum-values", dict(original, code="broken !!!"))
        with self.assertRaises(SyntaxError):
            self.h.promote("sum-values")
        self.assertEqual(self.h.definition("sum-values", 1), original)

    def test_overlap(self):
        job = dict(
            tool="sum-values", v=1, time="08:00", zone="UTC", input={"values": []}
        )
        self.h.schedule(job)
        due = self.h.rows("SELECT due FROM schedules")[0]["due"]
        with patch("ki.engine.time.time", return_value=due):
            self.h.tick()
        with patch("ki.engine.time.time", return_value=due + 3 * 86400):
            self.h.tick()
        self.assertEqual(self.h.rows("SELECT pending FROM schedules")[0]["pending"], 3)
        self.assertEqual(len(self.h.rows("SELECT id FROM runs")), 1)
        with self.h.db:
            self.h.db.execute("UPDATE runs SET state='completed'")
        with patch("ki.engine.time.time", return_value=due + 3 * 86400 + 1):
            self.h.tick()
        self.assertEqual(len(self.h.rows("SELECT id FROM runs")), 2)

    def test_dst(self):
        tz = ZoneInfo("America/New_York")
        before = dt.datetime(2026, 3, 7, 12, tzinfo=tz).timestamp()
        next_dt = dt.datetime.fromtimestamp(next_time("02:30", tz.key, before), tz)
        self.assertEqual(next_dt.day, 9)

    def test_sandbox(self):
        work = self.h.home / "work"
        work.mkdir()
        private = self.h.home / "private.txt"
        private.write_text("private")
        (work / "link").symlink_to(private)
        body = """import pathlib, subprocess, sys, socket
pathlib.Path('ok').write_text('worked')
for name in ('../private.txt','link'):
    try: pathlib.Path(name).read_text()
    except PermissionError: pass
    else: raise AssertionError(name)
p=subprocess.run([sys.executable,'-ISc',"open('../private.txt').read()"],capture_output=True)
assert p.returncode and b'PermissionError' in p.stderr
try: socket.create_connection(('127.0.0.1',18765),timeout=1)
except PermissionError: pass
else: raise AssertionError('network was allowed')
"""
        subprocess.run(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                profile(work, False),
                sys.executable,
                "-ISc",
                body,
            ],
            check=True,
            cwd=work,
        )

    def test_launcher(self):
        with launcher_files() as (binary, model):
            args = command("qwen3-coder-next")
            self.assertEqual(args[0], str(binary))
            self.assertEqual(args[args.index("--model") + 1], str(model))
            self.assertNotIn("caffeinate", " ".join(args))
            self.assertEqual(args[args.index("--host") + 1], "127.0.0.1")


class ReviewTest(unittest.TestCase):
    def test_cancel_persists(self):
        with tempfile.TemporaryDirectory() as temp:
            h = Hub(Path(temp))
            rid = h.submit("sum-values", 1, {"values": []})
            h.cancel(rid)
            h.db.close()
            h = Hub(Path(temp))
            self.assertEqual(h.rows("SELECT state FROM runs")[0]["state"], "cancelled")
            h.db.close()

    def test_foreign_listener(self):
        with tempfile.TemporaryDirectory() as temp:
            h = Hub(Path(temp))
            with (
                patch("ki.service.output", return_value="p88\ncIDE\nn*:18080"),
                patch("ki.service.identity", return_value="started IDE"),
            ):
                self.assertEqual(h.service.status(True)["state"], "conflict")
                with self.assertRaises(ValueError):
                    h.service.action("start", {})
                with self.assertRaises(ValueError):
                    h.service.action("stop", {})
            h.db.close()

    def test_schema(self):
        from ki.schema import validate

        schema = {
            "type": "object",
            "required": ["amount"],
            "properties": {"amount": {"type": "number"}},
        }
        validate({"amount": 5}, schema)
        with self.assertRaises(ValueError):
            validate({"amount": True}, schema)
        with self.assertRaises(ValueError):
            validate({}, schema)


class InferenceQueueTest(unittest.TestCase):
    def test_fifo_cancel_and_model_wait(self):
        import threading
        import time

        from ki.server import Queue

        class Backend:
            model = "a"

            def status(self):
                return dict(state="ready", model=self.model)

        service = Backend()
        queue = Queue(service)
        seen = []

        def enter(n, model):
            try:
                with queue.slot(model):
                    seen.append(n)
            except ValueError:
                seen.append("cancelled")

        threads = []
        with queue.slot("a"):
            for n, model in [(1, "a"), (2, "a"), (3, "b")]:
                t = threading.Thread(target=enter, args=(n, model), daemon=True)
                threads.append(t)
                t.start()
                for _ in range(100):
                    with queue.cv:
                        if len(queue.items) == n + 1:
                            break
                    time.sleep(0.005)
            with queue.cv:
                queue.cancel(queue.items[2]["id"])
            threads[1].join(1)
        threads[0].join(2)
        self.assertEqual(seen, ["cancelled", 1])
        with queue.cv:
            service.model = "b"
            queue.cv.notify_all()
        threads[2].join(2)
        self.assertEqual(seen, ["cancelled", 1, 3])


class PermissionTest(unittest.TestCase):
    def test_network_opt_in(self):
        import socket

        with tempfile.TemporaryDirectory() as temp, socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            code = f"import socket; socket.create_connection(('127.0.0.1',{port}),timeout=2).close()"
            cmd = [
                "/usr/bin/sandbox-exec",
                "-p",
                profile(Path(temp), True),
                sys.executable,
                "-ISc",
                code,
            ]
            subprocess.run(cmd, check=True)


class LaunchSettingTest(unittest.TestCase):
    def test_context(self):
        with launcher_files() as (binary, model):
            args = command("qwen3-coder-next", 8192)
            self.assertEqual(args[0], str(binary))
            self.assertEqual(args[args.index("--model") + 1], str(model))
            self.assertEqual(args[args.index("--ctx-size") + 1], "8192")
            for value in (0, -1, 1.5, True, 2**32):
                with self.assertRaises(ValueError):
                    command("qwen3-coder-next", value)

    def test_apps(self):
        from ki.service import development_apps

        with patch(
            "ki.service.output",
            return_value="42 /Applications/Xcode.app/Contents/MacOS/Xcode\n43 /Applications/Xcode.app/Contents/MacOS/Xcode-helper",
        ):
            apps = development_apps()
        self.assertEqual(apps[0]["pids"], [42])
        self.assertEqual({app["id"] for app in apps}, {"xcode", "vscode", "opencode"})
