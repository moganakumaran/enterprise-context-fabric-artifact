"""v6: stale-at-registration mutants for the freshness element (E5). Offline, US$0.
Why: the shared model withheld every freshness case, and the injected stale result is altered AFTER registration, so the ledger
comparison also catches it. Here the stale age is written consistently into the returned result AND the ledger entry, so only the age
bound can catch it. Input: every trace the unmasked gate releases in the four live trace sets (W1 shared 80, W1 local 80, TPC-DS Haiku 40,
TPC-DS Sonnet 40 = 240). Mutation: extraction_age_days = 3 in both places.
Pre-registered (lock written first): unmasked gate withholds 240/240 ('stale'); E5 open releases 240/240; E3+E5 open releases 240/240;
E3 open, E0, E1, E2 open withhold 240/240; every closed mask withholds 240/240.
  python freshness_mutants.py --stage freeze | run"""
import argparse, copy, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE/'tpcds'));sys.path.append(str(HERE.parent/'v4_placement'))
from run_ablation import load_set, trace, request_view
from gate_v5 import gate_check_v5
from ablation_gate import gate_masked, ELEMENTS, MODES
LOCK=HERE/'freshness_mutants_lock.json'
FILES=['freshness_mutants.py','run_ablation.py','ablation_gate.py','gate_v5.py','tpcds/contracts.py','ablation_protocol_lock.json']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def mutants():
    out=[]
    for name in ('w1_shared','w1_local','tpcds_haiku','tpcds_sonnet'):
        cases,oracle,recs=load_set(name)
        for r in recs:
            v=request_view(cases[r['case_id']]);t=trace(r)
            if not gate_check_v5(v,t)[0]:continue
            t=copy.deepcopy(t)
            for res in t['tool_results']:
                if res.get('status')=='ok':res['extraction_age_days']=3
            for e in t['evidence_ledger'].values():e['extraction_age_days']=3
            out.append((name,v,t))
    return out
PRED={'none':0,'E5|open':240,'E3+E5|open':240,'E3|open':0,'E0|open':0,'E1|open':0,'E2|open':0,'closed_all':0}
def freeze():
    assert not LOCK.exists();LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'mutants':240,'prediction_released':PRED,'cost_usd':0},indent=2)+'\n');print('frozen')
def run():
    lock=json.loads(LOCK.read_text());assert lock['sha256']==hashes(),'changed after freeze'
    ms=mutants();assert len(ms)==240,len(ms);res={}
    for mask in [None,*ELEMENTS]:
        for mode in MODES:
            if mask is None and mode=='closed':continue
            res[f'{mask or "none"}|{mode}']=sum(gate_masked(v,t,mask,mode)[0] for _,v,t in ms)
    got={'none':res['none|open'],'E5|open':res['E5|open'],'E3+E5|open':res['E3+E5|open'],'E3|open':res['E3|open'],'E0|open':res['E0|open'],'E1|open':res['E1|open'],'E2|open':res['E2|open'],'closed_all':max(v for k,v in res.items() if k.endswith('closed'))}
    misses=[(k,got[k],PRED[k]) for k in PRED if got[k]!=PRED[k]]
    out={'status':'Stale-at-registration mutants; lock verified; US$0.','mutants':len(ms),'released_by_mask':res,'prediction_misses':misses}
    (HERE/'outputs/freshness_mutants.json').write_text(json.dumps(out,indent=1)+'\n');print(json.dumps(res));print('misses:',misses or 'none')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['freeze','run'],required=True);x=a.parse_args();{'freeze':freeze,'run':run}[x.stage]()
