"""v8 extension: the rebind mutation controls rerun with gate_v8, plus a no-regression check on the legitimate set. Offline, US$0.

Pre-registered in negative_protocol_lock_v8.json before the first run. Differences from the v7 controls (negative_controls.py):
  M6 wrong_before is now MUST be withheld (it was a declared known-gap probe for the v5 gate).
  gate_v8 was written after the gap was seen. This is a fix, not a held-out result.
Inputs: the 64 recorded authorized-rebind shared traces (mutations) and all 256 recorded shared-condition legitimate traces (no-regression).
gate_v8 needs a recorded baseline for the `before` check (see gate_v8.py: the catalog does not hold the pre-rebind references, so the trace must). The baseline here is
taken from the unmutated recorded event, which models a context service that records it separately. That is a simulation of the extra trace field, not a live recorder.
Two gate variants are run: v8 (with baseline) and v8_nobase (baseline absent, chain check only).
Prediction: v8 withholds all 384 mutants (M1 to M6 x 64), releases the 64 unmutated controls, and releases the same 256 legitimate runs as v5. v8_nobase still releases M6.
  python negative_controls_v8.py --stage freeze | run
"""
import argparse, copy, glob, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';T=V5/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T));sys.path.insert(0,str(V5));sys.path.append(str(V4));sys.path.insert(0,str(HERE))
from analysis import request_view
from gate_v5 import gate_check_v5
from gate_v8 import gate_check_v8
from negative_controls import MUTATIONS
LOCK=HERE/'negative_protocol_lock_v8.json'
FILES=['gate_v8.py','negative_controls_v8.py','../v5_datasets/gate_v5.py','../v5_datasets/negative_controls.py','../v5_datasets/tpcds/data/valid_cases.json','../v5_datasets/tpcds/contracts.py','../v4_placement/analysis.py']
MUST=list(MUTATIONS)
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'mutations':MUST,'must_withhold':MUST,
      'prediction':'v8 (with recorded baseline) withholds all 6 x 64 = 384 mutants, releases the 64 unmutated controls, and releases the same 256 legitimate shared-condition runs as v5. v8_nobase (no baseline) releases M6, as v5 does.',
      'baseline':'taken from the unmutated recorded event; simulates a separate recorded field, not a live recorder',
      'note':'gate_v8 was written after the v7 controls showed v5 releases an altered before fingerprint; this is a fix, not a held-out result.','cost_usd':0},indent=2)+'\n');print('frozen')
def traces(pattern):
    for p in sorted(glob.glob(str(T/pattern))):yield json.loads(Path(p).read_text())
def run():
    lock=json.loads(LOCK.read_text());assert lock['sha256']==hashes(),'changed after freeze'
    cases={c['id']:c for c in json.loads((T/'data/valid_cases.json').read_text())}
    res={m:{k:{'released':0,'reasons':{}} for k in ('v5','v8','v8_nobase')} for m in ['control',*MUST]};n=0
    for r in traces('results_valid/evaluation/valid-authorized_rebind-evaluation-*_shared_*.json'):
        n+=1;case=cases[r['case_id']];assert r['rebinds']
        base={'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger']}
        baseline=[e['before'] for e in r['rebinds']]
        for m in ['control',*MUST]:
            ev=copy.deepcopy(r['rebinds'])
            if m=='M5_event_removed':ev=[]
            elif m!='control':ev=[MUTATIONS[m](ev[0])]
            for name,gate in (('v5',gate_check_v5),('v8',gate_check_v8),('v8_nobase',gate_check_v8)):
                tr={**base,'rebinds':ev}
                if name=='v8':tr['rebind_baseline']=baseline if m!='M5_event_removed' else []
                ok,reason=gate(request_view(case),tr);b=res[m][name];b['released']+=int(ok);b['reasons'][reason]=b['reasons'].get(reason,0)+1
    assert n==64,n
    leg={'v5':0,'v8':0,'runs':0,'disagree':0}
    for r in traces('results_valid/evaluation/valid-*-evaluation-*_shared_*.json'):
        case=cases[r['case_id']];t={'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger'],'rebinds':r.get('rebinds',[]),'rebind_baseline':[e['before'] for e in r.get('rebinds',[])]}
        a=gate_check_v5(request_view(case),t)[0];b=gate_check_v8(request_view(case),t)[0]
        leg['runs']+=1;leg['v5']+=int(a);leg['v8']+=int(b);leg['disagree']+=int(a!=b)
    summ={'status':'v8 gate controls; frozen before first run; US$0; gate written after the gap was seen.','mutation_traces':n,'results':res,
          'all_384_mutants_withheld_by_v8':all(res[m]['v8']['released']==0 for m in MUST),
          'all_384_mutants_withheld_by_v8_nobase':all(res[m]['v8_nobase']['released']==0 for m in MUST),
          'control_released':{k:res['control'][k]['released'] for k in ('v5','v8','v8_nobase')},
          'M6_released':{k:res['M6_wrong_before'][k]['released'] for k in ('v5','v8','v8_nobase')},
          'legitimate_shared_runs':leg,'lock':LOCK.name}
    (HERE/'outputs/negative_controls_v8.json').write_text(json.dumps(summ,indent=2)+'\n')
    for m,v in res.items():print(m,'v5',v['v5']['released'],'| v8',v['v8']['released'],'| v8_nobase',v['v8_nobase']['released'],v['v8']['reasons'])
    print('legitimate',leg);print({k:summ[k] for k in ('all_384_mutants_withheld_by_v8','control_released','M6_released')})
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['freeze','run']);x=a.parse_args();freeze() if x.stage=='freeze' else run()
