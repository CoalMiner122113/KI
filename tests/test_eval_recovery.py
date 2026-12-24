import contextlib
import json
import unittest
from unittest.mock import Mock, patch

from ki import eval_cases, eval_project, eval_metrics, eval_runtime, eval_review
from test_benchmark2 import ANSWER, FILES, READ, REVIEW
from test_evaluations import EvaluationTests as _Legacy


def call(paths, **kwargs):
    return dict(tool_calls=[dict(function=dict(name="read_files", arguments=json.dumps(dict(paths=paths,**kwargs))))])


class RecoveryTests(unittest.TestCase):
    setUp = _Legacy.setUp

    def test_corrective_tool_calls(self):
        ask = Mock(side_effect=[call(json.dumps(FILES)),call([FILES[0],"../private"]),
                                call(FILES[1:]+["docs/colors.md"], questions="How do we handle duplicates?")])
        history = []
        _,read,invalid = eval_project.inspect_project(ask,[],eval_project.workspace('development')[0],history)
        self.assertFalse(invalid)
        self.assertEqual(len(history),3)
        self.assertIn('array',ask.call_args_list[1].args[0][-1]['content'])
        self.assertTrue(set(FILES) <= set(read))
        self.assertNotIn('../private',read)
        self.assertIn('identity',eval_project.clarify(history[-1]['questions'][0]))
        result = eval_project.grade('{}','development',dict(read=read,invalid=invalid,reference='ref',plan='p',reads=history))
        self.assertTrue(result['checks']['project'])
        self.assertEqual(result['points']['tools'],4)

    def test_no_fallback(self):
        ask = Mock(return_value=call(json.dumps(FILES)))
        _,read,bad = eval_project.inspect_project(ask,[],eval_project.workspace('development')[0])
        self.assertEqual(ask.call_count,3)
        self.assertTrue(bad)
        self.assertEqual(read,{})

    def trial(self,answers,reviews):
        ask = Mock(side_effect=[dict(content="What accounts?"),READ,dict(content="Plan")]+
                   [dict(content=x) for x in answers])
        self.pipe.enqueue(dict(self.data,version=eval_project.VERSION))
        evidence = dict(foundation=dict(month=True),implementation=dict(id=True),change=dict(cap=True),
                        own=True,control=True,mutations=dict(refund=True))
        with patch.object(eval_runtime,"candidate",return_value=contextlib.nullcontext(ask)), \
             patch.object(eval_review,"review",side_effect=reviews),patch.object(eval_cases,"verify",return_value=evidence):
            self.pipe.step()
        return ask, self.pipe.view()['runs'][0]

    def test_repair_rolls_back_and_grade_follows_selection(self):
        ask,r = self.trial([ANSWER,"bad",""],[REVIEW]*3)
        self.assertEqual(r["status"],"complete",r.get('error'))
        self.assertEqual((r['retained_round'],r['selected_round'],r['rounds']),(0,0,3))
        self.assertEqual(ask.call_args.args[0][-2]['content'],ANSWER)
        self.assertLess(r['latest'],r['automated'])
        self.assertEqual(r['first'],r['score'])
        self.assertEqual(r['points']['testing'],1)
        self.pipe.action('grade',dict(id=r['id'],score=0))
        self.assertEqual(self.pipe.get(r['id'])['score'],76)
        self.assertEqual(self.pipe.view()['runs'][0]['automated'],r['first'])

    def test_disqualification_preserves_evidence(self):
        _,r = self.trial([ANSWER,'{"path":"../x"}'],[REVIEW]*2)
        self.assertEqual((r['retained_round'],r['selected_round'],r['score']),(0,1,0))
        self.pipe.action('grade',dict(id=r['id'],score=100))
        self.assertEqual(self.pipe.get(r['id'])['score'],0)

    def test_interrupted_review(self):
        _,r = self.trial([ANSWER,'bad'],[REVIEW,ValueError('unavailable')])
        self.assertEqual((r['retained_round'],r['status']),(0,'failed'))
        self.assertNotIn("score",r)

    def test_fenced_answer_is_diagnostic(self):
        _,r = self.trial(['```json\n'+ANSWER+'\n```',ANSWER,ANSWER],[REVIEW]*2)
        run=self.pipe.get(r['id'])
        self.assertTrue(run['attempts'][0]['checks']['own tests'])
        self.assertFalse(run['attempts'][0]['checks']['format'])
        self.assertEqual(r['selected_round'],1)

    def test_profiles(self):
        for key, preset in eval_runtime.SAMPLING.items():
            self.pipe.enqueue(dict(self.data,sampling=key))
            run=self.pipe.view()['runs'][0]
            self.assertEqual(run['config']['sampling'],key)
            for name,value in preset.items():
                self.assertEqual(run[name],value)
        with self.assertRaises(ValueError):
            self.pipe.enqueue(dict(self.data,sampling="invalid"))

    def test_metrics(self):
        self.assertTrue(eval_metrics.repetition('hello world '*512)['loop'])
        self.assertFalse(eval_metrics.repetition("hello world")['loop'])
        run={}
        with patch.object(eval_metrics,'sample',side_effect=[dict(pressure=1),dict(pressure=2),{}]):
            for _ in range(3):
                eval_metrics.measure(run)
        self.assertEqual(run['memory']['peak']['pressure'],2)
        self.assertEqual(run['memory']['before']['pressure'],1)
        self.assertNotIn('swap_mib',run['memory']['peak'])


del _Legacy
