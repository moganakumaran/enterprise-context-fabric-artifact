"""v7 post hoc (T4): record checks for two leftover items. Offline, US$0, read-only.
  (a) Sonnet 4.6 shared-services unsupported answers by family sum to 31.
  (b) The ledger holds 615 Sonnet 4.6 calls but Section 7.7 cites 600 unique responses: the other 15 are the smoke test.
  ../v5_datasets/.venv/bin/python -B leftovers.py"""
import glob, json, sqlite3
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds'
fam=json.loads((V5/'outputs/second_model_extras.json').read_text())['unsupported_and_supported_by_family']['shared']
by={k.split(':')[0]:v for k,v in fam.items() if k.endswith(':unsupported') and v}
def keys(d):
    s=set()
    for p in glob.glob(str(T/'results_second_model'/d/'*.json')):s|=set(json.loads(Path(p).read_text()).get('model_cache_keys',[]))
    return s
sm,mn,fg=keys('smoke'),keys('main'),keys('final_gate')
con=sqlite3.connect(f"file:{T/'results/spending.sqlite'}?mode=ro",uri=True)
led=con.execute("select count(*) from calls where model like '%sonnet-4-6%' and status='complete'").fetchone()[0]
out={'sonnet46_shared_unsupported_by_family':by,'sum':sum(by.values()),'ledger_sonnet46_complete_calls':led,'unique_responses_main':len(mn),'unique_responses_smoke':len(sm),
     'smoke_overlap_with_main':len(sm&mn),'gate_stage_responses_not_in_main':len(fg-mn),'main_plus_smoke':len(mn|sm),'extra_calls_explained_by_smoke':led-len(mn)==len(sm-mn)}
assert out['sum']==31 and out['extra_calls_explained_by_smoke'] and led==len(mn|sm)
(HERE/'outputs/leftovers.json').write_text(json.dumps(out,indent=1)+'\n');print(json.dumps(out))
