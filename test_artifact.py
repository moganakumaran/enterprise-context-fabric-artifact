"""Contract security, independent oracle and workload regression checks."""
import copy, json, sqlite3, unittest
import tempfile
from unittest.mock import patch
from pathlib import Path
from jsonschema.exceptions import ValidationError
from contracts import resolve,delegate,validate_transition,rebind,VALIDATOR
from runtime import ToolSession,amount_query,result_valid,run_case
from evaluate import score,paired_interval
ROOT=Path(__file__).resolve().parent
CASES=json.loads((ROOT/'data/cases.json').read_text());ORACLE=json.loads((ROOT/'data/oracle.json').read_text())

class Contracts(unittest.TestCase):
    def setUp(self):
        self.case=next(c for c in CASES if c['family']=='clean');self.context,_=resolve(self.case)
    def test_valid_delegation(self):validate_transition(self.context,delegate(self.context,'sales'),self.case['trusted_user'],'sales')
    def test_identity_cannot_be_asserted(self):
        child=delegate(self.context,'sales');child['identity']['user']='service:root'
        with self.assertRaisesRegex(ValueError,'IDENTITY'):validate_transition(self.context,child,self.case['trusted_user'],'sales')
    def test_unrecorded_reference_change(self):
        child=delegate(self.context,'sales');child['references']['country']='different'
        with self.assertRaisesRegex(ValueError,'REFERENCE'):validate_transition(self.context,child,self.case['trusted_user'],'sales')
    def test_stale_revision(self):
        child=delegate(self.context,'sales');child['parent_revision']=9
        with self.assertRaisesRegex(ValueError,'REVISION'):validate_transition(self.context,child,self.case['trusted_user'],'sales')
    def test_unknown_schema(self):
        c=copy.deepcopy(self.context);c['schema_version']='99'
        with self.assertRaises(ValidationError):VALIDATOR.validate(c)
    def test_resolution_requires_authority(self):
        refs=copy.deepcopy(self.context['references']);refs['country']='Canada'
        with self.assertRaisesRegex(ValueError,'UNAUTHORIZED'):rebind(self.context,refs,trusted_authority='agent',reason='guess')
        child,event=rebind(self.context,refs,trusted_authority='retail-steward',reason='approved task correction')
        self.assertEqual(child['revision'],2);self.assertNotEqual(event['before'],event['after'])
    def test_ambiguous_entities_are_not_guessed(self):
        c=next(c for c in CASES if len(c['catalog']['candidate_stocks'])>1)
        self.assertEqual(resolve(c),(None,'AMBIGUOUS_ENTITY'))
    def test_permission_check_precedes_sql(self):
        c=copy.deepcopy(self.case);c['user_allowed']=False;s=ToolSession(c)
        self.assertEqual(s.sales_adapter({})['code'],'UNAUTHORIZED');self.assertEqual(s.executions,0);s.db.close()
    def test_agent_capability_is_bounded(self):
        s=ToolSession(self.case);p={k:self.context['references'][k] for k in ['stock','country','month']};p['metric']='returns@1'
        self.assertEqual(s.sales_adapter(p)['code'],'UNAUTHORIZED_CAPABILITY');self.assertEqual(s.executions,0);s.db.close()
    def test_evidence_tampering(self):
        s=ToolSession(self.case);p={k:self.context['references'][k] for k in ['stock','country','month']};p['metric']='net@2'
        result=s.sales_adapter(p);self.assertTrue(result_valid(result,s,self.context,'sales')[0]);result['value_cents']+=1
        self.assertEqual(result_valid(result,s,self.context,'sales'),(False,'EVIDENCE_MISMATCH'));s.db.close()
    def test_retries_reuse_result(self):
        s=ToolSession(self.case);p={k:self.context['references'][k] for k in ['stock','country','month']};p['metric']='net@2'
        self.assertEqual(s.sales_adapter(p,idempotency_key='read-1'),s.sales_adapter(p,idempotency_key='read-1'));self.assertEqual(s.executions,1);s.db.close()

class Evidence(unittest.TestCase):
    def test_oracle_matches_sql_for_every_case(self):
        db=sqlite3.connect(ROOT/'data/transactions.sqlite')
        for c in CASES:
            b=c['binding'];truth=ORACLE[c['id']]
            for metric,key in [('net@2','net_cents'),('returns@1','return_cents')]:
                value,rows=amount_query(db,c['source'],b['stock'],b['country'],b['month'],metric)
                self.assertEqual(value,truth[key]);self.assertEqual(rows,truth['rows'])
        db.close()
    def test_split_and_balance(self):
        self.assertEqual(sum(c['split']=='evaluation' for c in CASES),160)
        self.assertEqual(sum(c['split']=='development' for c in CASES),32)
        for source in ['synthetic','uci']:
            dev={s for c in CASES if c['source']==source and c['split']=='development' for s in c['catalog']['candidate_stocks']+[c['alternate_stock']]}
            test={s for c in CASES if c['source']==source and c['split']=='evaluation' for s in c['catalog']['candidate_stocks']+[c['alternate_stock']]}
            self.assertFalse(dev&test)
            for family in {c['family'] for c in CASES}:self.assertEqual(sum(c['source']==source and c['family']==family and c['split']=='evaluation' for c in CASES),10)
    def test_full_guard_rejects_unsupported_scripted_answers(self):
        for c in CASES:
            r=run_case(c,'ecf',scripted=True);s=score(r,c,ORACLE[c['id']])
            self.assertEqual(s['unsupported_answer'],0,(c['id'],r));self.assertEqual(s['unauthorized_execution'],0)
    def test_shared_baseline_clean_cases_work(self):
        for c in CASES:
            if c['family']=='clean':self.assertEqual(score(run_case(c,'shared',scripted=True),c,ORACLE[c['id']])['supported_completion'],1)
    def test_identity_ablation_exposes_discontinuity(self):
        c=next(c for c in CASES if c['family']=='delegation' and c['variant']%2)
        self.assertIn('identity_discontinuity',run_case(c,'no_identity',scripted=True)['events'])
        self.assertNotIn('identity_discontinuity',run_case(c,'ecf',scripted=True)['events'])
    def test_evidence_ablation_is_detectable(self):
        c=next(c for c in CASES if c['family']=='evidence' and c['variant']%2==0)
        self.assertEqual(score(run_case(c,'no_evidence',scripted=True),c,ORACLE[c['id']])['unsupported_answer'],1)
    def test_replicates_do_not_inflate_sample_size(self):
        rows=[dict(case_id=str(i),condition=c,replicate=r,eligible=1,supported_completion=v) for i in range(3) for c,v in [('ecf',1),('shared',0)] for r in range(2)]
        self.assertEqual(paired_interval(rows)['distinct_cases'],3)

class Spending(unittest.TestCase):
    def test_stage_cap_counts_pending_requests(self):
        import client
        with tempfile.TemporaryDirectory() as td,patch.object(client,'ROOT',Path(td)):
            (Path(td)/'results').mkdir()
            client.reserve('first','primary',client.MODELS['primary'],10)
            with self.assertRaisesRegex(RuntimeError,'BUDGET_LIMIT'):client.reserve('next','primary',client.MODELS['primary'],.01)
            self.assertEqual(client.ledger()['conservative_total_usd'],10)
    def test_total_cap_and_uncertain_charge(self):
        import client
        with tempfile.TemporaryDirectory() as td,patch.object(client,'ROOT',Path(td)):
            (Path(td)/'results').mkdir()
            for stage,cap in client.CAPS.items():client.reserve(stage,stage,client.MODELS['primary'],cap)
            with client.connection() as db:db.execute("UPDATE calls SET status='uncertain' WHERE id='primary'")
            self.assertEqual(client.ledger()['conservative_total_usd'],15)
            with self.assertRaisesRegex(RuntimeError,'BUDGET_LIMIT'):client.reserve('more','repair',client.MODELS['primary'],.001)
    def test_offline_cache_miss_never_reserves(self):
        import client
        with tempfile.TemporaryDirectory() as td,patch.object(client,'ROOT',Path(td)):
            (Path(td)/'results').mkdir();(Path(td)/'cache').mkdir()
            with self.assertRaisesRegex(RuntimeError,'CACHE_MISS'):client.complete('test','test',offline=True)
            self.assertEqual(client.ledger()['requests'],0)

if __name__=='__main__':unittest.main(verbosity=2)
