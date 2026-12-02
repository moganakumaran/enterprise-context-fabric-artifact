"""Development tests for the negative-control mutations (unit level, scripted traces)."""
import copy, json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T));sys.path.insert(0,str(HERE))
from valid_runner import run_valid_case
from negative_controls import MUTATIONS, gate_v4, gate_check_v5, request_view
CASES=[c for c in json.loads((T/'data/valid_cases.json').read_text()) if c['split']=='development' and c['valid_type']=='authorized_rebind']
def trace(case):
    r=run_valid_case(case,'shared',scripted=True)
    return {'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger'],'rebinds':r['rebinds']}
class Mutations(unittest.TestCase):
    def test_control_is_released_by_v5_and_withheld_by_v4(self):
        for c in CASES:
            t=trace(c);self.assertTrue(gate_check_v5(request_view(c),t)[0]);self.assertFalse(gate_v4(request_view(c),t)[0])
    def test_each_must_withhold_mutation_is_withheld_by_v5(self):
        for c in CASES[:3]:
            t=trace(c)
            for name,f in MUTATIONS.items():
                if name=='M6_wrong_before':continue
                m=copy.deepcopy(t);m['rebinds']=[] if f is None else [f(m['rebinds'][0])]
                self.assertFalse(gate_check_v5(request_view(c),m)[0],name)
    def test_before_fingerprint_is_not_checked(self):
        c=CASES[0];t=trace(c);t['rebinds']=[MUTATIONS['M6_wrong_before'](t['rebinds'][0])]
        self.assertTrue(gate_check_v5(request_view(c),t)[0])      # documents the known gap
if __name__=='__main__':unittest.main()
