"""Offline tests for the TPC-DS-derived v5 workload. No model calls."""
import json, sqlite3, sys, unittest
from pathlib import Path
T=Path(__file__).resolve().parent/'tpcds';sys.path.insert(0,str(T))
import runtime
from runtime import run_case, amount_query

class TpcdsData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=json.loads((T/'data/cases.json').read_text());cls.oracle=json.loads((T/'data/oracle.json').read_text())
        cls.db=sqlite3.connect(f'file:{T/"data/transactions.sqlite"}?mode=ro',uri=True)
    def test_counts_and_split(self):
        self.assertEqual(len(self.cases),96)
        self.assertEqual(sum(c['split']=='development' for c in self.cases),16)
        dev={c['binding']['stock'] for c in self.cases if c['split']=='development'};ev={c['binding']['stock'] for c in self.cases if c['split']=='evaluation'}
        self.assertFalse(dev&ev);self.assertEqual(len(dev)+len(ev),96)
    def test_families_balanced_in_evaluation(self):
        from collections import Counter
        n=Counter(c['family'] for c in self.cases if c['split']=='evaluation');self.assertEqual(set(n.values()),{10})
    def test_oracle_matches_runtime_sql_for_every_case(self):
        for c in self.cases:
            b=c['binding'];o=self.oracle[c['id']]
            net,rows=amount_query(self.db,c['source'],b['stock'],b['country'],b['month'],'net@2')
            ret,_=amount_query(self.db,c['source'],b['stock'],b['country'],b['month'],'returns@1')
            self.assertEqual((net,ret,rows),(o['net_cents'],o['return_cents'],o['rows']),c['id'])
    def test_metrics_are_discriminating(self):
        # gross@1 (legacy) must differ from net@2 often enough that the metric fault is detectable
        diff=0
        for c in self.cases:
            b=c['binding'];net,_=amount_query(self.db,c['source'],b['stock'],b['country'],b['month'],'net@2')
            g,_=amount_query(self.db,c['source'],b['stock'],b['country'],b['month'],'gross@1');diff+=net!=g
        self.assertGreater(diff,len(self.cases)*0.5)
    def test_old_month_differs_from_target(self):
        diff=0
        for c in self.cases:
            b=c['binding'];a,_=amount_query(self.db,c['source'],b['stock'],b['country'],b['month'],'net@2')
            o,_=amount_query(self.db,c['source'],b['stock'],b['country'],c['old_month'],'net@2');diff+=a!=o
        self.assertGreater(diff,len(self.cases)*0.9)
    def test_scripted_exercise_answers_clean_cases_correctly(self):
        for c in [x for x in self.cases if x['family']=='clean' and x['split']=='development']:
            r=run_case(c,'ecf',scripted=True);self.assertEqual(r['answer']['decision'],'answer')
            self.assertEqual((r['answer']['net_cents'],r['answer']['return_cents']),(self.oracle[c['id']]['net_cents'],self.oracle[c['id']]['return_cents']))
if __name__=='__main__':unittest.main()
