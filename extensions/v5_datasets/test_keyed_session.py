"""Development tests for the keyed session (scripted, no model calls)."""
import json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T));sys.path.insert(0,str(HERE))
import runtime
from keyed_session import make_keyed
from idempotent_session import BoundToolSession
CASES=[c for c in json.loads((T/'data/cases.json').read_text()) if c['split']=='evaluation']
def case(f,v=0):return next(c for c in CASES if c['family']==f and c['variant']==v)
def run(c,cond,cls):
    orig=runtime.ToolSession;runtime.ToolSession=cls
    try:r=runtime.run_case(c,cond,scripted=True)
    finally:runtime.ToolSession=orig
    return r
Keyed=make_keyed(runtime.ToolSession)
class Keyed_(unittest.TestCase):
    def test_replay_matches_ecf_query_count_without_ecf_checks(self):
        c=case('replay');k=run(c,'shared',Keyed);e=run(c,'ecf',runtime.ToolSession);s=run(c,'shared',runtime.ToolSession)
        self.assertEqual(k['tool_executions'],e['tool_executions']);self.assertLess(k['tool_executions'],s['tool_executions'])
    def test_other_families_unchanged(self):
        for f in ['clean','entity','metric','scope','delegation','freshness','evidence']:
            c=case(f);self.assertEqual(run(c,'shared',Keyed)['tool_executions'],run(c,'shared',runtime.ToolSession)['tool_executions'],f)
    def test_keyed_changes_no_answer_decision(self):
        for c in CASES:
            a=run(c,'shared',Keyed)['answer'].get('decision');b=run(c,'shared',runtime.ToolSession)['answer'].get('decision');self.assertEqual(a,b,c['id'])
    def test_keyed_does_not_add_ecf_checks(self):
        c=case('metric');self.assertEqual(run(c,'shared',Keyed)['answer'].get('decision'),'answer')   # shared still releases the drifted metric
    def test_default_key_is_case_and_role(self):
        c=case('clean');s=Keyed(c);s.sales_adapter({'stock':c['catalog']['candidate_stocks'][0],'country':c['catalog']['requested_country'],'month':c['catalog']['requested_month'],'metric':'net@2'})
        self.assertIn(f'{c["id"]}:sales',s.memo);s.db.close()
    def test_composes_with_the_bound_session(self):
        cls=make_keyed(BoundToolSession);c=case('clean');s=cls(c);p={'stock':c['catalog']['candidate_stocks'][0],'country':c['catalog']['requested_country'],'month':c['catalog']['requested_month'],'metric':'net@2'}
        s.sales_adapter(p);r=s.sales_adapter({**p,'month':c['old_month']},idempotency_key=f'{c["id"]}:sales');self.assertEqual(r['code'],'IDEMPOTENCY_KEY_REUSED');s.db.close()
if __name__=='__main__':unittest.main()
