"""Development tests (not held-out): the valid-request pipeline accepts legitimate work and the gates enforce policy.
Scripted driver; no model calls. Includes the rebind negative controls (unauthorized authority, blank reason, silent drift)."""
import copy, json, sys, unittest
from pathlib import Path
T=Path(__file__).resolve().parent/'tpcds';sys.path.insert(0,str(T))
from valid_runner import run_valid_case, build_context, CONDITIONS
from gate_v5 import gate_check_v5
from contracts import resolve, delegate, rebind
CASES=json.loads((T/'data/valid_cases.json').read_text());ORACLE=json.loads((T/'data/valid_oracle.json').read_text())
def first(t,split='evaluation'):return next(c for c in CASES if c['valid_type']==t and c['split']==split)
class Counts(unittest.TestCase):
    def test_sizes_and_disjoint_items(self):
        ev=[c for c in CASES if c['split']=='evaluation'];self.assertEqual(len(ev),128);self.assertEqual(len(CASES),152)
        frozen={c['binding']['stock'] for c in json.loads((T/'data/cases.json').read_text())};used={c['binding']['stock'] for c in CASES}
        self.assertFalse(frozen&used);self.assertEqual(len(used),152)
class ValidAccepted(unittest.TestCase):
    def test_every_type_released_with_oracle_values_in_every_condition(self):
        for t in ['fresh_clean','authorized_rebind','unchanged_retry']:
            c=first(t)
            for cond in CONDITIONS:
                if t=='authorized_rebind' and cond=='final_gate_v4':continue   # recorded as FINDING below
                r=run_valid_case(c,cond,scripted=True);o=ORACLE[c['id']]
                self.assertEqual(r['answer']['decision'],'answer',(t,cond,r.get('gate')));self.assertEqual((r['answer']['net_cents'],r['answer']['return_cents']),(o['net_cents'],o['return_cents']))
    def test_rebind_event_is_recorded_and_revision_advanced(self):
        ctx,err,ev=build_context(first('authorized_rebind'));self.assertIsNone(err);self.assertEqual((ctx['revision'],len(ev)),(2,1));self.assertEqual(ev[0]['authority'],'retail-steward')
class GateFindings(unittest.TestCase):
    def test_FINDING_v4_gate_rejects_a_legitimate_rebind_but_v5_accepts(self):
        c=first('authorized_rebind');v4=run_valid_case(c,'final_gate_v4',scripted=True);v5=run_valid_case(c,'final_gate_v5',scripted=True)
        self.assertNotEqual(v4['answer']['decision'],'answer');self.assertEqual(v5['answer']['decision'],'answer')
class NegativeControls(unittest.TestCase):
    def trace(self,c):
        r=run_valid_case(c,'shared',scripted=True);return {'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger'],'rebinds':r['rebinds']}
    def test_unauthorized_rebind_authority_rejected_at_the_operation(self):
        c=first('authorized_rebind');ctx,_=resolve(c)
        with self.assertRaises(ValueError):rebind(ctx,ctx['references'],trusted_authority='analyst',reason='x')
    def test_blank_reason_rejected_at_the_operation(self):
        c=first('authorized_rebind');ctx,_=resolve(c)
        with self.assertRaises(ValueError):rebind(ctx,ctx['references'],trusted_authority='retail-steward',reason='  ')
    def test_gate_rejects_recorded_event_with_wrong_authority(self):
        c=first('authorized_rebind');t=self.trace(c);t['rebinds']=[dict(t['rebinds'][0],authority='analyst')];self.assertEqual(gate_check_v5(c,t),(False,'rebind_unauthorized'))
    def test_gate_rejects_event_whose_after_state_differs_from_references(self):
        c=first('authorized_rebind');t=self.trace(c);t['rebinds']=[dict(t['rebinds'][0],after='0'*64)];self.assertEqual(gate_check_v5(c,t),(False,'rebind_references'))
    def test_silent_reference_drift_without_event_rejected(self):
        c=first('authorized_rebind');t=self.trace(c);t['rebinds']=[];self.assertFalse(gate_check_v5(c,t)[0])   # revisions advanced but nothing authorises it
    def test_clean_case_with_a_forged_rebind_event_rejected(self):
        c=first('fresh_clean');t=self.trace(c);ctx,_=resolve(c);t['rebinds']=[{'context_id':c['id'],'from_revision':1,'to_revision':2,'authority':'retail-steward','reason':'forged','after':'0'*64}];self.assertFalse(gate_check_v5(c,t)[0])
    def test_cannot_issue_model_requests_in_gate_conditions(self):
        with self.assertRaises(RuntimeError):run_valid_case(first('fresh_clean'),'final_gate_v5',model='claude-haiku-4-5-20251001',replicate=99)
if __name__=='__main__':unittest.main()
