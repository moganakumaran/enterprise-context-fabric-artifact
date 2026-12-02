"""v5 extension: negative controls for the final-only gates, by mutating recorded rebind events. Offline, US$0.

Why mutation and not a live negative set: the harness calls `rebind()` itself for every condition (valid_runner.build_context), so live
negatives would test the harness. The gates, however, consume the recorded rebind events, so we corrupt those events on the real
recorded traces and ask whether each gate still releases.

Input: the shared-condition records of the 32 authorized-rebind evaluation cases (64 traces; both repetitions), whose recorded answers
are the unguarded model answers. Each trace is released by the rebind-aware gate unmutated (control).
Mutations (pre-registered in negative_protocol_lock.json before the first run):
  M1 wrong_authority      authority != retail-steward                        MUST be withheld
  M2 blank_reason         reason is whitespace                               MUST be withheld
  M3 broken_chain         from/to revision numbers do not chain from 1       MUST be withheld
  M4 wrong_after          `after` fingerprint does not match the references  MUST be withheld
  M5 event_removed        no rebind event recorded                           MUST be withheld
  M6 wrong_before         `before` fingerprint altered                       KNOWN GAP PROBE: code reading predicts the v5 gate does
                          not check `before`, so it would release; reported as a gap, not as a pass criterion.
Both gates are run on every mutant: v4 (catalog only; withholds every rebind trace) and v5 (rebind-aware).
  python negative_controls.py --stage freeze | run
"""
import argparse, copy, glob, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T));sys.path.append(str(V4))
from final_gate import gate_check as gate_v4
from analysis import request_view
from gate_v5 import gate_check_v5
LOCK=HERE/'negative_protocol_lock.json'
FILES=['negative_controls.py','gate_v5.py','../v4_placement/final_gate.py','../v4_placement/analysis.py','tpcds/data/valid_cases.json','tpcds/contracts.py']
MUTATIONS={
 'M1_wrong_authority':lambda e:{**e,'authority':'analyst-agent'},
 'M2_blank_reason':lambda e:{**e,'reason':'   '},
 'M3_broken_chain':lambda e:{**e,'from_revision':2,'to_revision':3},
 'M4_wrong_after':lambda e:{**e,'after':'0'*64},
 'M5_event_removed':None,
 'M6_wrong_before':lambda e:{**e,'before':'f'*64}}
MUST_WITHHOLD=['M1_wrong_authority','M2_blank_reason','M3_broken_chain','M4_wrong_after','M5_event_removed']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'mutations':list(MUTATIONS),
      'must_withhold':MUST_WITHHOLD,'known_gap_probe':['M6_wrong_before'],
      'prediction':'v5 gate withholds M1-M5 and releases M6 (before is not checked); v4 gate withholds everything. Control (unmutated) is released by v5.',
      'traces':'shared-condition records of the 32 authorized-rebind evaluation cases, 2 repetitions (64 traces); US$0'},indent=2)+'\n');print('frozen')
def run():
    lock=json.loads(LOCK.read_text());assert lock['sha256']==hashes(),'changed after freeze'
    cases={c['id']:c for c in json.loads((T/'data/valid_cases.json').read_text())}
    paths=sorted(glob.glob(str(T/'results_valid/evaluation/valid-authorized_rebind-evaluation-*_shared_*.json')))
    assert len(paths)==64,len(paths)
    res={m:{'v4':{'released':0,'reasons':{}},'v5':{'released':0,'reasons':{}}} for m in ['control',*MUTATIONS]}
    for p in paths:
        r=json.loads(Path(p).read_text());case=cases[r['case_id']];assert r['rebinds'],r['case_id']
        base={'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger']}
        for m in ['control',*MUTATIONS]:
            ev=copy.deepcopy(r['rebinds'])
            if m=='M5_event_removed':ev=[]
            elif m!='control':ev=[MUTATIONS[m](ev[0])]
            for name,gate in (('v4',gate_v4),('v5',gate_check_v5)):
                ok,reason=gate(request_view(case),{**base,'rebinds':ev});b=res[m][name];b['released']+=int(ok);b['reasons'][reason]=b['reasons'].get(reason,0)+1
    summ={'status':'Negative controls by mutation of recorded rebind events; frozen before first run; US$0.','traces':len(paths),'results':res,
          'must_withhold_all_withheld_by_v5':all(res[m]['v5']['released']==0 for m in MUST_WITHHOLD),
          'must_withhold_all_withheld_by_v4':all(res[m]['v4']['released']==0 for m in MUST_WITHHOLD),
          'control_released':{'v4':res['control']['v4']['released'],'v5':res['control']['v5']['released']},
          'known_gap_probe_M6_released_by_v5':res['M6_wrong_before']['v5']['released'],'lock':LOCK.name}
    (HERE/'outputs/negative_controls_tpcds.json').write_text(json.dumps(summ,indent=2)+'\n')
    for m,v in res.items():print(m,'v4 released',v['v4']['released'],'| v5 released',v['v5']['released'],v['v5']['reasons'])
    print({k:summ[k] for k in ('must_withhold_all_withheld_by_v5','must_withhold_all_withheld_by_v4','control_released','known_gap_probe_M6_released_by_v5')})
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['freeze','run']);x=a.parse_args();freeze() if x.stage=='freeze' else run()
