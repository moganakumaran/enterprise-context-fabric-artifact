"""Development tests (not held-out) for the repair mechanism study. Scripted driver; no model calls."""
import json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T));sys.path.insert(0,str(HERE))
from repair_run import run_condition, run_ecf_repair, run_final, report_for, CONDITIONS
from write_path import score_effects
from contracts import resolve
CASES=[c for c in json.loads((T/'data/cases.json').read_text()) if c['split']=='evaluation'];ORACLE=json.loads((T/'data/oracle.json').read_text())
def case(f,v=None,pred=None):return next(c for c in CASES if c['family']==f and (v is None or c['variant']==v) and (pred is None or pred(c)))
def run(c,cond,sem='oneshot',**kw):return run_condition(c,cond,0,sem,scripted=True,**kw)
def eff(rec,c):return score_effects(rec,c,ORACLE[c['id']])
def rel(rec):return rec['answer'].get('decision')=='answer'
METRIC=lambda:case('metric',0)
class NoFault(unittest.TestCase):
    def test_clean_needs_no_repair_anywhere(self):
        c=case('clean',0)
        for cond in CONDITIONS:
            r=run(c,cond);self.assertTrue(rel(r),cond);self.assertEqual(r['attempts'],{'sales':0,'returns':0});self.assertEqual(r['tool_executions'],2,cond);self.assertEqual(eff(r,c)['wrong_published'],0)
class Handoff(unittest.TestCase):
    def test_metric_oneshot_costs_by_placement(self):
        c=METRIC();q={cond:run(c,cond)['tool_executions'] for cond in CONDITIONS}
        self.assertEqual(q,{'ecf_repair':2,'final_a':4,'final_b':4,'final_c':3})
        for cond in CONDITIONS:self.assertTrue(rel(run(c,cond)),cond)
    def test_metric_persistent_is_never_released(self):
        c=METRIC()
        for cond in CONDITIONS:
            r=run(c,cond,'persistent');self.assertFalse(rel(r),cond);self.assertEqual(eff(r,c)['released_workflow'],0)
        self.assertEqual(run(c,'ecf_repair','persistent')['tool_executions'],1);self.assertEqual(run(c,'final_c','persistent')['tool_executions'],4)
    def test_writes_ecf_never_wrong_final_only_compensates(self):
        c=METRIC();e=eff(run(c,'ecf_repair'),c);f=eff(run(c,'final_c'),c)
        self.assertEqual((e['wrong_published'],e['retractions']),(0,0));self.assertEqual((f['wrong_published'],f['retractions']),(1,1))
    def test_identity_repair_is_a_reissued_handoff_without_a_model_call(self):
        c=case('delegation',pred=lambda c:c['user_allowed'])
        for sem,want in (('oneshot',True),('persistent',False)):
            r=run(c,'ecf_repair',sem);self.assertEqual(rel(r),want);self.assertEqual(r['reproposals'],0)
class ResultFaults(unittest.TestCase):
    def test_evidence_and_freshness_oneshot_recover_persistent_do_not(self):
        for f in ('evidence','freshness'):
            for v in (0,1):
                c=case(f,v)
                for cond in CONDITIONS:
                    self.assertTrue(rel(run(c,cond)),(f,v,cond));self.assertFalse(rel(run(c,cond,'persistent')),(f,v,cond))
    def test_evidence_oneshot_queries(self):
        c=case('evidence',0);self.assertEqual({k:run(c,k)['tool_executions'] for k in CONDITIONS},{'ecf_repair':3,'final_a':4,'final_b':4,'final_c':3})
class Compensation(unittest.TestCase):
    def test_withheld_workflow_leaves_no_live_message_under_any_condition(self):
        c=METRIC()
        for cond in CONDITIONS:
            r=run(c,cond,'persistent');pubs=[e for e in r['effects'] if e['kind']=='publish'];rets={e['payload']['retracts'] for e in r['effects'] if e['kind']=='retract'}
            self.assertEqual({e['seq'] for e in pubs},rets,cond)
class NeverRepaired(unittest.TestCase):
    def test_ambiguity_and_denial(self):
        amb=case('entity',pred=lambda c:resolve(c)[0] is None);den=case('delegation',pred=lambda c:not c['user_allowed'])
        for c in (amb,den):
            for cond in CONDITIONS:
                r=run(c,cond);self.assertFalse(rel(r));self.assertEqual(r['attempts'],{'sales':0,'returns':0},cond);self.assertEqual(r['reproposals'],0);self.assertEqual(r['tool_executions'],0)
class Guardrails(unittest.TestCase):
    def test_reproposal_cannot_switch_the_binding(self):
        c=METRIC();bad=dict(stock=c['alternate_stock'],decision='query',country=c['catalog']['requested_country'],month=c['catalog']['requested_month'],metric=c['catalog']['approved_metrics']['sales'])
        r=run_ecf_repair(c,0,'oneshot',scripted=True,override=bad)
        self.assertFalse(rel(r));self.assertGreaterEqual(r['reproposals_changed_binding'],1);self.assertEqual(eff(r,c)['published'],1)   # only the returns role published
        self.assertTrue(all(e['payload']['stock']==c['catalog']['candidate_stocks'][0] for e in r['effects'] if e['kind']=='publish'))
    def test_report_has_references_only(self):
        c=METRIC();ctx,_=resolve(c);p={'stock':c['catalog']['candidate_stocks'][0],'country':c['catalog']['requested_country'],'month':c['catalog']['requested_month'],'metric':'gross@1'}
        rep=report_for(c,ctx,'sales','PROPOSAL_CONTEXT_MISMATCH',p,None);self.assertEqual(set(rep),{'obligation','boundary','role','code','fields','expected','found'})
        self.assertEqual((rep['fields'],rep['expected'],rep['found']),(['metric'],{'metric':'net@2'},{'metric':'gross@1'}))
        txt=json.dumps(rep)
        for k in ('value_cents','net_cents','evidence_id','return_cents'):self.assertNotIn(k,txt)
    def test_attempt_index_is_recorded(self):
        r=run(METRIC(),'ecf_repair');self.assertEqual([h.get('attempt') for h in r['handoffs'] if h['role']=='sales'],[1])
class Location(unittest.TestCase):
    def test_final_only_location_matches_the_boundary_check_code(self):
        for f,v in (('entity',1),('metric',0),('scope',0),('delegation',1),('evidence',0),('evidence',1),('freshness',0),('freshness',1)):
            c=case(f,v);e=run(c,'ecf_repair','persistent');g=run(c,'final_c','persistent')
            self.assertEqual({(r,code) for r,a,code in e['violation_codes']},{(r,code) for r,a,code in g['violation_codes']},(f,v))
class Recovery(unittest.TestCase):
    def test_every_repairable_oneshot_case_recovers_with_correct_values_in_every_condition(self):
        for c in CASES:
            if c['family'] in ('metric','scope','evidence','freshness') or (c['family']=='entity' and resolve(c)[0]) or (c['family']=='delegation' and c['user_allowed']):
                for cond in CONDITIONS:
                    r=run(c,cond);s=eff(r,c);self.assertTrue(rel(r),(c['id'],cond))
                    final=[e for e in r['effects'] if e['kind']=='publish'][-2:];self.assertEqual(sum(1 for e in final if e['payload']['value_cents'] in (ORACLE[c['id']]['net_cents'],ORACLE[c['id']]['return_cents'])),2)
if __name__=='__main__':unittest.main()

