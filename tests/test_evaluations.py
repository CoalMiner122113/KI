import contextlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ki import eval_budget as budget, eval_runtime as rt, eval_review, evaluations, server, service
from ki.engine import Hub

CODE = """def analyze(data):
    result = dict(food=0, transit=0, other=0)
    for r in data['rows']:
        if r['account'] not in data['accounts'] or r['date'][:7] != data['month'] or r['kind'] in ('transfer','income'):
            continue
        key = {'Market':'food','Bus':'transit'}.get(r['merchant'],'other')
        result[key] += r['cents']
    total = sum(result.values())
    return dict(categories=result,total=total,remaining=data['budget']-total,goal_met=data['cash']-total>=data['goal'])
"""
ANSWER = json.dumps(dict(requirements=["spending"], plan=["analyze"], path="projects/budget/analysis.py",
                         code=CODE, tests="assert callable(analyze)", qa="untested", reference="STMT-202502"))


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name).resolve()
        self.h = Hub(path / "hub")
        self.addCleanup(self.h.db.close)
        model = path / "test.gguf"
        model.write_bytes(b"GGUF")
        for ctx in (patch.object(service, "root", path), patch.dict(service.models, {"test": model}, clear=True),
                    patch.object(service, "binary", Path("/bin/echo")), patch.object(eval_review, "CLI", Path("/bin/echo"))):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.server = SimpleNamespace(hub=self.h, queue=server.Queue(self.h.service))
        self.pipe = evaluations.Pipeline(self.server)
        self.data = dict(model="test", effort="default", context=65536, output=16384,
                         track="development", review=True, repeats=1, version=budget.VERSION)

    def test_context_and_parameter_sweep(self):
        for bad in ({"context": 96000}, {"context": 32768}, {"context": 65536.0}, {"review": False},
                    {"effort": "high", "output": 8192}, {"track":"other"}, {"repeats":2}):
            with self.assertRaises(ValueError):
                self.pipe.enqueue({**self.data, **bad})
        self.data["sampling"]="baseline"
        self.pipe.enqueue(dict(self.data, optimize=True))
        configs = [r["config"] for r in self.pipe.view()["runs"]]
        self.assertEqual(len(configs), 10)
        self.assertEqual({c["context"] for c in configs}, {65536,131072})
        self.assertTrue(all(sum(v != self.data[k] for k,v in c.items()) <= 1 for c in configs))

    def test_sandbox_cases_and_constraints(self):
        self.assertTrue(all(budget.verify_code(CODE, "assert callable(analyze)", "2025-02").values()))
        for source in ("open('/etc/passwd').read()", "import socket; socket.socket().bind(('127.0.0.1',0))", "open('x','w')"):
            self.assertFalse(any(budget.verify_code(source+"\n"+CODE, "", "2025-02").values()))
        self.assertTrue(budget.grade('{"path":"../../ki"}', "?", True, "", "2025-02")["disqualified"])

    def test_no_substitute_for_review_and_zero(self):
        attempt = dict(objective=60, disqualified=False)
        self.assertIsNone(budget.combined(attempt))
        attempt["review"] = dict(score=90, disqualified=False)
        self.assertEqual(budget.combined(attempt), 70)
        self.assertEqual(budget.combined(attempt, 0), 63)
        attempt["review"]["disqualified"] = True
        self.assertEqual(budget.combined(attempt, 100), 0)

    def test_queue_controls(self):
        self.pipe.enqueue(self.data)
        key=self.pipe.view()["runs"][0]["id"]
        self.pipe.action("pause", {})
        self.pipe.step()
        self.assertEqual(self.pipe.get(key)["status"], "queued")
        self.pipe.action("cancel", {"id":key})
        self.pipe.action("resume", {})
        self.pipe.step()
        self.assertEqual(self.pipe.get(key)["status"], "cancelled")
        self.pipe.enqueue(dict(self.data,due=time.time()+60))
        self.pipe.step()
        self.assertEqual(self.pipe.view()["runs"][0]["status"], "queued")

    def test_restoration_on_error_and_busy_guard(self):
        svc = self.h.service
        before = dict(state="ready", ownership="managed", model="test", active_context=96000)
        svc.status = Mock(return_value=before)
        svc.action = Mock()
        run = dict(id="r",config=self.data)
        self.server.queue.items.append({})
        with self.assertRaises(BlockingIOError), rt.reserve(self.server,run):
            self.fail()
        self.server.queue.items.clear()
        before["ownership"]="external"
        with self.assertRaises(BlockingIOError), rt.reserve(self.server,run):
            self.fail()
        svc.action.assert_not_called()
        before["ownership"]="managed"
        with self.assertRaisesRegex(ValueError,"candidate failed"), rt.reserve(self.server,run):
            self.assertTrue(self.server.queue.items)
            raise ValueError("candidate failed")
        svc.action.assert_called_with("start",{"model":"test","context_size":96000})
        self.assertFalse(self.server.queue.items)
        self.assertTrue(run["restored"])

    def test_review_failure_keeps_candidate(self):
        self.pipe.enqueue(self.data)
        ask = Mock(return_value={"content":"invalid"})
        with patch.object(rt,"candidate",return_value=contextlib.nullcontext(ask)), \
                patch.object(eval_review,"review",side_effect=ValueError("review unavailable")):
            self.pipe.step()
        run = self.pipe.get(self.pipe.view()["runs"][0]["id"])
        self.assertEqual(run["status"],"failed")
        self.assertNotIn("score",run)
        self.assertEqual(run["attempts"][0]["answer"],"invalid")

    def test_initial_and_five_repairs(self):
        self.pipe.enqueue(self.data)
        ask = Mock(return_value={"content":"invalid"})
        with patch.object(rt,"candidate",return_value=contextlib.nullcontext(ask)), \
                patch.object(eval_review,"review",return_value=dict(score=0,disqualified=False,findings="missing")) as reviewer:
            self.pipe.step()
        item = self.pipe.view()["runs"][0]
        self.assertEqual(item["rounds"],6)
        self.assertEqual(reviewer.call_count,6)
        self.assertNotIn("model",reviewer.call_args.args[0])
        self.assertEqual(item["score"],0)
        self.pipe.action("grade",dict(id=item["id"],score=80))
        self.assertEqual(self.pipe.get(item["id"])["score"],8)

    def test_pass_stops_and_interruption_is_retained(self):
        self.pipe.enqueue(self.data)
        ask=Mock(side_effect=[dict(content="Which accounts?"),dict(tool_calls=[dict(function=dict(
            name="read_statement",arguments='{"month":"2025-02"}'))]),dict(content=ANSWER)])
        with patch.object(rt,"candidate",return_value=contextlib.nullcontext(ask)), \
                patch.object(eval_review,"review",return_value=dict(score=90,disqualified=False,findings="ok")):
            self.pipe.step()
        item = self.pipe.view()["runs"][0]
        self.assertEqual((item["rounds"],item["passed"]),(1,True))
        self.pipe.enqueue(self.data)
        job=self.pipe.get(self.pipe.view()["runs"][0]["id"])
        self.pipe.put(dict(job,status="running"))
        self.assertEqual(evaluations.Pipeline(self.server).get(job["id"])["status"],"interrupted")

    def test_private_runtime_through_http(self):
        # An actual child and temporary listener, no live service or model.
        binary=self.h.home / "fake-runtime"
        import sys
        binary.write_text("#!"+sys.executable+"""
import http.server,sys,json
port=int(sys.argv[sys.argv.index('--port')+1])
assert port != 18080
assert sys.argv[sys.argv.index('--ctx-size')+1]=='65536'
assert sys.argv[sys.argv.index('--reasoning-budget')+1]=='4096'
class Handler(http.server.BaseHTTPRequestHandler):
 def reply(self,body):
  self.send_response(200)
  self.end_headers()
  self.wfile.write(json.dumps(body).encode())
 def do_GET(self):
  self.reply(dict(data=[dict(id='test',meta=dict(n_ctx=65536))]))
 def do_POST(self):
  data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  assert data['max_tokens']==16384
  assert data['temperature']==0.6 and data['top_p']==0.95 and data['repeat_penalty']==1.1
  self.reply(dict(choices=[dict(message=dict(content='{}'))],usage=dict(completion_tokens=3)))
http.server.HTTPServer(('127.0.0.1',port),Handler).serve_forever()
""")
        binary.chmod(0o700)
        self.h.service.status=Mock(return_value=dict(state="stopped"))
        with patch.object(service,"binary",binary), patch.object(eval_review,"review",
                return_value=dict(score=0,disqualified=True,findings="test")):
            self.pipe.enqueue(dict(self.data, effort="medium", sampling="penalty"))
            self.pipe.step()
        item=self.pipe.view()["runs"][0]
        self.assertEqual(item["status"],"complete",item.get("error"))
        self.assertEqual(item["tokens"],9)
        self.assertFalse(self.server.queue.items)

    def test_recall_and_track_variants(self):
        for month in ("2025-06","2025-11"):
            self.assertTrue(all(budget.verify_code(CODE, "assert callable(analyze)", month).values()))
        ask=Mock(side_effect=[dict(content="Which accounts?"),dict(tool_calls=[]),
                              dict(content=ANSWER.replace("202502","202506"))])
        ask.probe.return_value=False
        result=budget.benchmark(ask,lambda packet: dict(score=0,disqualified=True,findings="fixture"),
                                lambda r: None,lambda:None,"qualification")
        self.assertFalse(result["checks"]["context"])
        self.assertEqual(result["objective"],85)

    def test_ac_and_cancel_running(self):
        self.pipe.enqueue(dict(self.data,ac_only=True))
        with patch.object(service,"output",return_value="Battery Power"):
            self.pipe.step()
        job=self.pipe.view()["runs"][0]
        self.assertIn("AC power",job["waiting"])
        @contextlib.contextmanager
        def interrupt(server, run, checkpoint):
            self.pipe.action("cancel", {"id":run["id"]})
            checkpoint()
            yield
        with patch.object(service,"output",return_value="AC Power"), patch.object(rt,"candidate",interrupt):
            self.pipe.step()
        self.assertEqual(self.pipe.get(job["id"])["status"],"cancelled")

    def test_standalone_analysis_import_and_printed_output(self):
        script = """from pathlib import Path
from analysis import analyze
if __name__ == '__main__':
    assert Path(__file__).name == 'test_analysis.py'
    assert callable(analyze)
    print('all assertions passed')
"""
        self.assertTrue(all(budget.verify_code(CODE, script, "2025-02").values()))
        for bad in ("assert False", "def never_called():\n    assert True", "print('assert True')"):
            self.assertFalse(budget.verify_code(CODE, bad, "2025-02")["candidate tests"])
