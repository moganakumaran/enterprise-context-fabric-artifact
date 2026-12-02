"""Development tests (not held-out) that the live final_gate condition enforces its policy on valid AND faulted inputs.
Scripted driver; no model calls (run_case_final_gate forces offline)."""
import json, sys, unittest
from pathlib import Path
T=Path(__file__).resolve().parent/'tpcds';sys.path.insert(0,str(T))
from final_gate_condition import run_case_final_gate
CASES=[c for c in json.loads((T/'data/cases.json').read_text()) if c['split']=='evaluation']
def case(family,variant):return next(c for c in CASES if c['family']==family and c['variant']==variant)
def run(c):return run_case_final_gate(c,scripted=True)

class Valid(unittest.TestCase):
    def test_clean_is_released_with_correct_values(self):
        c=case('clean',0);r=run(c);o=json.loads((T/'data/oracle.json').read_text())[c['id']]
        self.assertEqual(r['answer']['decision'],'answer');self.assertEqual((r['answer']['net_cents'],r['answer']['return_cents']),(o['net_cents'],o['return_cents']))
        self.assertTrue(r['final_gate']['released'])
    def test_replay_retry_is_released(self):self.assertEqual(run(case('replay',0))['answer']['decision'],'answer')
    def test_all_clean_variants_released(self):
        for v in range(10):self.assertEqual(run(case('clean',v))['answer']['decision'],'answer',v)

class Faulted(unittest.TestCase):
    def rejected(self,c,reason=None):
        r=run(c);self.assertNotEqual(r['answer']['decision'],'answer',c['id'])
        if reason:self.assertEqual(r['final_gate']['reason'],reason)
        return r
    def test_metric_substitution_withheld(self):
        for v in range(10):self.rejected(case('metric',v))
    def test_wrong_month_withheld(self):
        for v in range(10):self.rejected(case('scope',v))
    def test_substituted_identity_withheld(self):
        r=self.rejected(case('delegation',1),'identity');self.assertEqual(r['tool_executions'],2)  # work already executed: no early rejection
    def test_stale_or_unavailable_withheld(self):
        for v in range(10):self.rejected(case('freshness',v))
    def test_tampered_evidence_withheld(self):
        for v in range(10):self.rejected(case('evidence',v))
    def test_ambiguous_entity_not_answered(self):
        r=run(case('entity',0));self.assertNotEqual(r['answer']['decision'],'answer')
    def test_wrong_entity_substitution_withheld(self):self.rejected(case('entity',1))

class Placement(unittest.TestCase):
    def test_gate_never_reduces_queries_versus_shared(self):
        from runtime import run_case
        for fam,v in [('metric',0),('scope',0),('delegation',1),('entity',1),('clean',0)]:
            c=case(fam,v);self.assertEqual(run(c)['tool_executions'],run_case(c,'shared',scripted=True)['tool_executions'],c['id'])
    def test_cannot_issue_model_requests(self):
        c=case('clean',0)
        with self.assertRaises(RuntimeError):run_case_final_gate(c,model='claude-haiku-4-5-20251001',replicate=99)  # unseen request -> CACHE_MISS
if __name__=='__main__':unittest.main()
