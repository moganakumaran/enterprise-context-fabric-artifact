"""Development tests (not held-out) for the write-path simulation. Scripted driver; no model calls."""
import json, sys, unittest
from pathlib import Path
T=Path(__file__).resolve().parent/'tpcds';sys.path.insert(0,str(T))
from write_path import run_write_case, score_effects, CONDITIONS
CASES=[c for c in json.loads((T/'data/cases.json').read_text()) if c['split']=='evaluation'];ORACLE=json.loads((T/'data/oracle.json').read_text())
def case(f,v):return next(c for c in CASES if c['family']==f and c['variant']==v)
def sc(c,cond):return score_effects(run_write_case(c,cond,scripted=True),c,ORACLE[c['id']])
class Valid(unittest.TestCase):
    def test_clean_publishes_two_correct_messages_in_every_condition(self):
        for cond in CONDITIONS:
            s=sc(case('clean',0),cond);self.assertEqual((s['published'],s['wrong_published'],s['retractions'],s['released_workflow']),(2,0,0,1),cond)
    def test_replay_publishes_once_per_role(self):
        for cond in CONDITIONS:self.assertEqual(sc(case('replay',0),cond)['published'],2,cond)
class NoWriteWhenGatewayDenies(unittest.TestCase):
    def test_unauthorised_user_writes_nothing(self):
        for cond in CONDITIONS:self.assertEqual(sc(case('delegation',0),cond)['published'],0,cond)
class Deferred(unittest.TestCase):
    def test_deferred_commits_only_released_workflows(self):
        for c in CASES:
            r=run_write_case(c,'final_gate_deferred',scripted=True);s=score_effects(r,c,ORACLE[c['id']])
            self.assertEqual(s['retractions'],0,c['id']);self.assertEqual(s['wrong_published'],0,c['id'])
            self.assertEqual(s['published'],2 if s['released_workflow'] else 0,c['id'])
    def test_deferred_answers_match_final_gate(self):
        for c in CASES:
            a=run_write_case(c,'final_gate',scripted=True);b=run_write_case(c,'final_gate_deferred',scripted=True)
            self.assertEqual((a['answer'],a['tool_executions']),(b['answer'],b['tool_executions']),c['id'])
class Placement(unittest.TestCase):
    def test_metric_fault(self):
        c=case('metric',0);e,f,s=sc(c,'ecf'),sc(c,'final_gate'),sc(c,'shared')
        self.assertEqual((e['wrong_published'],f['wrong_published']),(0,1));self.assertEqual(f['published'],2)
        self.assertGreaterEqual(f['retractions'],1);self.assertEqual(s['wrong_in_released_workflow'],1)   # no gate: wrong effect in a released workflow
    def test_substituted_identity_is_misattributed_only_without_early_check(self):
        c=case('delegation',1);self.assertEqual(sc(c,'ecf')['wrong_published'],0);self.assertGreaterEqual(sc(c,'final_gate')['wrong_published'],1)
    def test_ecf_never_publishes_a_wrong_message_in_any_case(self):
        for c in CASES:self.assertEqual(sc(c,'ecf')['wrong_published'],0,c['id'])
    def test_final_gate_never_releases_a_wrong_message_but_still_publishes_it(self):
        pub=0
        for c in CASES:
            s=sc(c,'final_gate');self.assertEqual(s['wrong_in_released_workflow'],0,c['id']);pub+=s['wrong_published']
        self.assertGreater(pub,0)
    def test_retraction_does_not_remove_the_published_message(self):
        c=case('metric',0);r=run_write_case(c,'final_gate',scripted=True)
        kinds=[e['kind'] for e in r['effects']];self.assertIn('retract',kinds);self.assertEqual(kinds.count('publish'),2)
    def test_cannot_issue_model_requests(self):
        with self.assertRaises(RuntimeError):run_write_case(case('clean',0),'ecf',model='claude-haiku-4-5-20251001',replicate=99)
if __name__=='__main__':unittest.main()
