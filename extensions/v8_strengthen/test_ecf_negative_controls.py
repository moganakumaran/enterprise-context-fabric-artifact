"""Development tests for the ECF negative controls (unit level)."""
import copy, json, sys, unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5));sys.path.insert(0,str(HERE))
from contracts import validate_transition
from jsonschema.exceptions import ValidationError
from valid_runner import build_context, run_valid_case
import ecf_negative_controls as N
CASE=[c for c in json.loads((T/'data/valid_cases.json').read_text()) if c['split']=='development' and c['valid_type']=='authorized_rebind'][0]
class Neg(unittest.TestCase):
    def setUp(self):
        self.parent,_,_=build_context(CASE);self.r=run_valid_case(CASE,'shared',scripted=True);self.h=self.r['handoffs'][0]
    def test_control_passes(self):validate_transition(self.parent,self.h['context'],self.h['trusted_user'],self.h['authenticated_agent'])
    def test_each_child_mutation_is_refused_with_its_code(self):
        for k,code in N.CHILD.items():
            try:validate_transition(self.parent,N.child_mut(k,self.h['context']),self.h['trusted_user'],self.h['authenticated_agent']);got='ACCEPTED'
            except ValidationError:got='SCHEMA_VALIDATION'
            except ValueError as e:got=str(e)
            self.assertEqual(got,code,k)
    def test_hashes_cover_all_files(self):self.assertEqual(len(N.hashes()),len(N.FILES))
if __name__=='__main__':unittest.main()
