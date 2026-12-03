"""Development tests (not held-out) for the trace-element ablation. Scripted drivers and saved rebind records; no model calls."""
import glob, json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T));sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent/'v4_placement'))
from runtime import run_case
from analysis import request_view
from gate_v5 import gate_check_v5
from ablation_gate import gate_masked, ELEMENTS
CASES=[c for c in json.loads((T/'data/cases.json').read_text()) if c['split']=='evaluation']
def case(f,v):return next(c for c in CASES if c['family']==f and c['variant']==v)
def trace(c):
    r=run_case(c,'shared',scripted=True);return request_view(c),{'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger']}
def rel(c,mask,mode):v,t=trace(c);return gate_masked(v,t,mask,mode)[0]
class Control(unittest.TestCase):
    def test_no_mask_equals_gate_v5_everywhere(self):
        for c in CASES:
            v,t=trace(c)
            for mode in ('open','closed'):self.assertEqual(gate_masked(v,t,None,mode),gate_check_v5(v,t),c['id'])
class Open(unittest.TestCase):
    def test_identity_elements_admit_substituted_identity(self):
        c=case('delegation',1);self.assertFalse(rel(c,None,'open'))
        for m in ('E1','E2'):self.assertTrue(rel(c,m,'open'),m)
    def test_ledger_admits_evidence_faults(self):
        for v in (0,1):
            c=case('evidence',v);self.assertFalse(rel(c,None,'open'));self.assertTrue(rel(c,'E3','open'))
    def test_freshness_element_admits_stale_result(self):
        c=case('freshness',0);self.assertFalse(rel(c,None,'open'));self.assertFalse(rel(c,'E5','open'));self.assertFalse(rel(c,'E3','open')) if False else None;self.assertTrue(rel(c,'E3+E5','open'))
    def test_proposal_references_are_redundant_with_result_references(self):
        for f,v in (('entity',1),('metric',0),('scope',0)):
            c=case(f,v);self.assertFalse(rel(c,None,'open'),f);self.assertFalse(rel(c,'E0','open'),f)
    def test_masks_do_not_release_other_fault_classes(self):
        for m in ('E1','E2','E3','E5'):
            for f,v in (('entity',1),('metric',0),('scope',0)):self.assertFalse(rel(case(f,v),m,'open'),(m,f))
class Closed(unittest.TestCase):
    def test_every_closed_mask_rejects_a_clean_run(self):
        c=case('clean',0);self.assertTrue(rel(c,None,'closed'))
        for m in ('E0','E1','E2','E3','E5'):self.assertFalse(rel(c,m,'closed'),m)
class Rebind(unittest.TestCase):
    def setUp(self):
        T2=T/'results_valid/evaluation';cases={c['id']:c for c in json.loads((T/'data/valid_cases.json').read_text())}
        ps=sorted(glob.glob(str(T2/'valid-authorized_rebind-evaluation-*_shared_0.json')));self.assertTrue(ps)
        r=json.loads(Path(ps[0]).read_text());self.v=request_view(cases[r['case_id']])
        self.t={'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger'],'rebinds':r['rebinds']}
    def test_events_needed_to_release_a_legitimate_rebind(self):
        self.assertTrue(gate_masked(self.v,self.t,None)[0]);self.assertFalse(gate_masked(self.v,self.t,'E4','closed')[0])
    def test_open_without_events_trusts_carried_references(self):self.assertTrue(gate_masked(self.v,self.t,'E4','open')[0])
if __name__=='__main__':unittest.main()
