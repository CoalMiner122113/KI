"""Synthetic checks for KI Benchmark 2.0. No real model or network calls."""
import contextlib
import json
import unittest
from unittest.mock import Mock, patch

from ki import eval_cases as cases, eval_project as suite, eval_review, eval_runtime, evaluations
from test_evaluations import EvaluationTests as _Legacy

TESTS = """from analysis import analyze
data = dict(month="2025-01", accounts=["a"], rows=[], cash=0, goal=0, budget=0)
r = analyze(data)
assert r["categories"] == {"food":0,"transit":0,"other":0}
assert r["goal_met"]
"""
ANSWER = json.dumps(dict(path=suite.PATH,code=cases.CONTROL,tests=TESTS,spec="Maintain API",qa="Pending",
                         reference="BUD-202502"))
FILES = [p for p in suite.workspace("development")[0] if "colors" not in p]
READ = dict(tool_calls=[dict(function=dict(name="read_files", arguments=json.dumps({"paths":FILES})))])
REVIEW = dict(score=100,disqualified=False,findings="ok",**suite.RUBRIC)


class BenchmarkTests(unittest.TestCase):
    setUp = _Legacy.setUp

    def test_legacy_and_qualification(self):
        self.pipe.enqueue(self.data)
        v2 = dict(self.data,track="qualification",version=suite.VERSION)
        with self.assertRaises(ValueError):
            self.pipe.enqueue(v2)
        self.pipe.enqueue(dict(v2,repeats=3))
        self.assertEqual(sum(r["version"]==suite.VERSION for r in self.pipe.view()["runs"]),3)
        self.assertEqual(len(self.pipe.view()["runs"]),4)
        with self.assertRaises(ValueError):
            self.pipe.enqueue(dict(self.data,version='old'))

    def test_behavior_and_mutations(self):
        evidence = cases.verify(cases.CONTROL,TESTS,'development')
        self.assertTrue(all(all(evidence[group].values()) for group in ('foundation','implementation','change')))
        self.assertTrue(evidence['own'] and evidence['control'])
        self.assertEqual({k for k,v in evidence['mutations'].items() if v},{'empty','goal boundary'})
        self.assertEqual(len(evidence['mutations']),15)
        self.assertFalse(cases.verify(cases.CONTROL,'assert False','qualification')['mutations'])
        self.assertFalse(cases.verify(cases.CONTROL,'def skipped(): assert False','holdout')['own'])
        bad = cases.verify("open('/etc/passwd').read()\n"+cases.CONTROL,TESTS,'development')
        self.assertFalse(any(bad['foundation'].values()))
        self.assertFalse(bad["own"])

    def test_oracle(self):
        for track, month in cases.MONTHS.items():
            data = {name:d for _,name,d in cases.cases(track)}
            self.assertEqual(data["monthly"]["month"],month)
            self.assertEqual(cases.analyze(data["monthly"])["total"],2000 if track=="holdout" else 1000)
            self.assertEqual(cases.analyze(data["combined"])["over_limit"],["z"])
            self.assertEqual(cases.analyze(data["order"])["over_limit"],["x","z"])
            self.assertEqual(cases.analyze(data["recurring"])["recurring"],1)
            self.assertEqual(cases.analyze(data["duplicate"])["remaining"],-1)
            self.assertEqual(cases.analyze(data["equality"])["over_limit"],[])
            self.assertEqual(cases.analyze(data["override"])["categories"]["other"],0)
            self.assertEqual(cases.analyze(data["empty"])["by_account"],dict(x=0,y=0,z=0))
            self.assertLess(cases.analyze(data["negative"])["total"],0)

    def test_discovery_path_and_read(self):
        self.assertEqual(set(suite.clarify("Any refunds?")),{"signs"})
        self.assertEqual(suite.clarify("Please help?"),{})
        self.assertTrue(suite.grade('{"path":"../ki"}',"development",
            dict(read={},invalid=True,reference="x",recall=False,plan=""))['disqualified'])
        for call in ({},dict(tool_calls=[dict(function=dict(name="read_files",arguments='{"paths":["../data"]}'))])):
            _,read,bad=suite.inspect_project(Mock(return_value=call),[],suite.workspace('development')[0])
            self.assertTrue(bad)
            self.assertFalse(read)

    def test_stages_scores_repairs_and_grading(self):
        ask = Mock(side_effect=[dict(content="What accounts?"),READ,dict(content="Plan"),dict(content="{}"),
                                dict(content=ANSWER),dict(content=ANSWER)])
        self.pipe.enqueue(dict(self.data,version=suite.VERSION))
        with patch.object(eval_runtime,"candidate",return_value=contextlib.nullcontext(ask)), \
             patch.object(eval_review,"review",return_value=REVIEW) as reviewer:
            self.pipe.step()
        r=self.pipe.view()["runs"][0]
        self.assertEqual(r['status'],'complete',r.get('error'))
        self.assertEqual(r['score'],round(77/0.9,2))
        self.assertEqual(r['rounds'],2)
        self.assertLess(r['first'],r['score'])
        self.assertEqual(r['points']['testing'],2)
        self.assertEqual(r['skills']['autonomy'],100)
        self.assertNotIn("model", reviewer.call_args.args[0])
        self.assertNotIn("mutations",reviewer.call_args.args[0])
        self.pipe.action('grade',dict(id=r['id'],score=0))
        graded=self.pipe.view()['runs'][0]
        self.assertEqual(graded['score'],77)
        self.assertEqual(graded['automated'],r['score'])

    def test_failed_review_and_stagnation(self):
        for review in (Mock(side_effect=ValueError('missing review')),Mock(return_value=REVIEW)):
            ask=Mock(side_effect=[dict(content='?'),{},{},{},dict(content='plan')]+[dict(content=str(i)) for i in range(6)])
            self.pipe.enqueue(dict(self.data,version=suite.VERSION))
            with patch.object(eval_runtime,'candidate',return_value=contextlib.nullcontext(ask)), \
                 patch.object(eval_review,'review',review):
                self.pipe.step()
            r=self.pipe.view()['runs'][0]
            if review.side_effect:
                self.assertEqual(r['status'],'failed')
                self.assertNotIn('score',r)
            else:
                self.assertEqual(r['rounds'],3)
                self.assertFalse(r['passed'])


del _Legacy
