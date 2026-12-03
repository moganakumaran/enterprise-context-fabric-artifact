"""Tests for the v7 post hoc checks. They read the outputs the scripts wrote (run disposition.py, repair_accounting.py, leftovers.py first)."""
import json, unittest
from pathlib import Path
O=Path(__file__).resolve().parent/'outputs'
J=lambda n:json.loads((O/n).read_text())
class Posthoc(unittest.TestCase):
    def test_stub_control_reproduces_first_workload_gate(self):
        c=J('disposition_stub_control.json')
        for cond in ('shared','local'):
            self.assertEqual((c[cond]['stub'],c[cond]['n']),(40,40));self.assertEqual(c[cond]['stub_equals_direct_apply_gate'],c[cond]['records'])
    def test_recount_changes_only_the_wrapper_label(self):
        r=J('disposition_recount.json');d=J('disposition.json')
        for k,v in r['gate_rows_recounted'].items():self.assertEqual((v['correct'],v['n'],v['unavailable']),(20,20,0));self.assertEqual(d[k]['correct'],10)
        for k,v in r['repair'].items():
            self.assertEqual((v['recounted']['correct'],v['recounted']['n']),(20,20))
            self.assertEqual(v['recorded']['correct'],20 if k.startswith('ecf_repair') else 10)
    def test_repair_accounting_reconciles(self):
        a=J('repair_accounting.json');R=a['rows']
        self.assertEqual(a['checks']['split_rule_violations'],{})
        for v in R.values():self.assertEqual(v['domain']+v['reproposal']+v['synthesis'],v['model_calls'])
        self.assertEqual([R[f'final_c|{s}']['retracted'] for s in('oneshot','persistent')],[110,390]);self.assertEqual([R[f'final_a|{s}']['retracted'] for s in('oneshot','persistent')],[210,590])
        self.assertEqual(a['reconcile']['terminal_ecf_model_calls']['counted_from_cache_keys'],480)
        self.assertEqual((R['ecf_repair|oneshot']['model_calls']-480,R['final_c|oneshot']['model_calls']-480),(50,150))
    def test_second_model_calls(self):
        l=J('leftovers.json');self.assertEqual((l['sum'],l['ledger_sonnet46_complete_calls'],l['unique_responses_main'],l['unique_responses_smoke']),(31,615,600,15));self.assertEqual(l['smoke_overlap_with_main'],0)
if __name__=='__main__':unittest.main()
