"""Development tests for gate_v8 (scripted traces)."""
import copy, json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5));sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent/'v4_placement'))
from valid_runner import run_valid_case
from negative_controls import MUTATIONS
from gate_v5 import gate_check_v5
from gate_v8 import gate_check_v8
from analysis import request_view
CASES=[c for c in json.loads((T/'data/valid_cases.json').read_text()) if c['split']=='development']
REB=[c for c in CASES if c['valid_type']=='authorized_rebind']
def trace(case):
    r=run_valid_case(case,'shared',scripted=True)
    return {'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger'],'rebinds':r['rebinds'],'rebind_baseline':[e['before'] for e in r['rebinds']]}
class V8(unittest.TestCase):
    def test_control_released(self):
        for c in REB:self.assertTrue(gate_check_v8(request_view(c),trace(c))[0])
    def test_wrong_before_is_withheld_with_new_reason(self):
        c=REB[0];t=trace(c);t['rebinds']=[MUTATIONS['M6_wrong_before'](t['rebinds'][0])]
        self.assertTrue(gate_check_v5(request_view(c),t)[0]);self.assertEqual(gate_check_v8(request_view(c),t),(False,'rebind_before'))
    def test_without_baseline_the_gap_remains(self):
        c=REB[0];t=trace(c);t['rebinds']=[MUTATIONS['M6_wrong_before'](t['rebinds'][0])];del t['rebind_baseline']
        self.assertTrue(gate_check_v8(request_view(c),t)[0])      # the catalog cannot supply the pre-rebind references
    def test_v5_reasons_are_unchanged(self):
        for c in REB[:3]:
            t=trace(c)
            for name,f in MUTATIONS.items():
                if name=='M6_wrong_before':continue
                m=copy.deepcopy(t);m['rebinds']=[] if f is None else [f(m['rebinds'][0])]
                if f is None:m['rebind_baseline']=[]
                self.assertEqual(gate_check_v8(request_view(c),m),gate_check_v5(request_view(c),m),name)
    def test_non_rebind_cases_unchanged(self):
        for c in [x for x in CASES if x['valid_type']!='authorized_rebind'][:6]:
            t=trace(c);self.assertEqual(gate_check_v8(request_view(c),t),gate_check_v5(request_view(c),t))
    def test_second_event_must_chain_from_previous_after(self):
        c=REB[0];t=trace(c);e=t['rebinds'][0]
        t['rebinds']=[e,{**e,'from_revision':2,'to_revision':3,'before':'0'*64}]
        self.assertFalse(gate_check_v8(request_view(c),t)[0])
if __name__=='__main__':unittest.main()
