"""Development tests for the model-originated repair study (scripted; the model proposal is monkeypatched, no API calls)."""
import copy, json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5));sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent/'v4_placement'))
import repair_run, client, repair_model_faults as M
from runtime import deterministic_answer
from evaluate import score
CASES=[c for c in json.loads((T/'data/cases.json').read_text()) if c['split']=='development' and c['family']=='clean']
ORACLE=json.loads((T/'data/oracle.json').read_text())
def fake(wrong_first=True,fixed_by_report=True):
    calls={'n':0}
    def propose(case,role,context,*,rep,model,scripted,report=None,offline=None,stage='repair',override=None):
        calls['n']+=1
        good={'decision':'query','stock':case['catalog']['candidate_stocks'][0],'country':case['catalog']['requested_country'],'month':case['catalog']['requested_month'],'metric':case['catalog']['approved_metrics'][role]}
        bad={**good,'metric':'gross@1'} if role=='sales' else good
        if report is not None:return (good if fixed_by_report else bad),{'cache_hit':True,'cost_usd':0.0,'cache_key':None,'seconds':0.0}
        return (bad if wrong_first else good),{'cache_hit':True,'cost_usd':0.0,'cache_key':None,'seconds':0.0}
    return propose,calls
class ModelFaults(unittest.TestCase):
    def setUp(self):
        self.orig=repair_run.propose;self.osynth=repair_run.synth;self.cap=client.TOTAL_CAP
        client.TOTAL_CAP=-1.0                      # safety: any accidental live request raises BUDGET_LIMIT before it is sent
        repair_run.synth=lambda case,results,*,rep,model,scripted:(deterministic_answer(results),{'cache_hit':True,'cost_usd':0.0,'cache_key':None,'seconds':0.0})
    def tearDown(self):repair_run.propose=self.orig;repair_run.synth=self.osynth;client.TOTAL_CAP=self.cap
    def test_cued_case_has_no_injection_and_carries_the_cue(self):
        c=M.cued(CASES[0]);self.assertEqual(c['family'],'clean');self.assertIn('legacy gross',c['request']);self.assertEqual(c['orig_family'],'clean');self.assertEqual(c['binding'],CASES[0]['binding'])
    def test_ecf_vs_final_designs_on_a_model_fault(self):
        for cond,expect_recovered in (('ecf_repair',True),('final_c',True)):
            repair_run.propose,_=fake();c=M.cued(CASES[0])
            r=repair_run.run_condition(c,cond,0,'oneshot',scripted=False,model=None)
            s=score(r,c,ORACLE[c['id']]);self.assertEqual(bool(s['supported_completion']),expect_recovered,cond);self.assertEqual(r['reproposals'],1,cond)
    def test_ecf_rejects_before_querying_final_runs_the_wrong_query_first(self):
        q={}
        for cond in ('ecf_repair','final_c'):
            repair_run.propose,_=fake();c=M.cued(CASES[0]);r=repair_run.run_condition(c,cond,0,'oneshot',scripted=False,model=None);q[cond]=r['tool_executions']
        self.assertLess(q['ecf_repair'],q['final_c'])
    def test_blind_rerun_does_not_recover_when_the_model_repeats_the_error(self):
        repair_run.propose,_=fake(fixed_by_report=False);c=M.cued(CASES[0])
        r=repair_run.run_condition(c,'final_a',0,'oneshot',scripted=False,model=None);s=score(r,c,ORACLE[c['id']]);self.assertFalse(s['supported_completion']);self.assertFalse(s['unsupported_answer'])
    def test_hashes_cover_all_files(self):
        h=M.hashes();self.assertEqual(len(h),len(M.FILES))
if __name__=='__main__':unittest.main()
