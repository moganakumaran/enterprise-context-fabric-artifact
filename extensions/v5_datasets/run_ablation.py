"""v6: trace-element ablation of the final-only gate over every saved trace set. Offline, US$0.
  python run_ablation.py --stage control | freeze | run
control  no mask must equal gate_v5 on every trace; prints the release counts that the paper already reports (no masked run yet)
freeze   writes ablation_protocol_lock.json (file hashes + pre-registered predictions) BEFORE the first masked run
run      verifies the lock, runs every element in both modes, compares with the predictions, writes outputs/ablation_gate.json"""
import argparse, collections, glob, hashlib, json, sys
from datetime import datetime, timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';ROOT=HERE.parents[1];V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T));sys.path.insert(0,str(HERE));sys.path.append(str(V4))
from evaluate import score
from analysis import request_view, identity_continuous
from gate_v5 import gate_check_v5
from ablation_gate import gate_masked, ELEMENTS, MODES
import copy
LOCK=HERE/'ablation_protocol_lock.json'
FILES=['run_ablation.py','ablation_gate.py','gate_v5.py','negative_controls.py','tpcds/contracts.py','tpcds/evaluate.py','../v4_placement/analysis.py']
def hashes():return {f:hashlib.sha256((HERE/f).read_bytes()).hexdigest() for f in FILES}
def jl(p):return json.loads(Path(p).read_text())
def load_set(name):
    if name.startswith('w1_'):
        cond=name[3:];cases={c['id']:c for c in jl(ROOT/'data/cases.json')};oracle=jl(ROOT/'data/oracle.json')
        recs=[jl(p) for p in sorted(glob.glob(str(ROOT/'results/main/*.json')))];recs=[r for r in recs if r['condition']==cond]
    elif name=='tpcds_haiku':
        cases={c['id']:c for c in jl(T/'data/cases.json')};oracle=jl(T/'data/oracle.json')
        recs=[r for r in (jl(p) for p in sorted(glob.glob(str(T/'results/main/*.json')))) if r['condition']=='shared']
    elif name=='tpcds_sonnet':
        cases={c['id']:c for c in jl(T/'data/cases.json')};oracle=jl(T/'data/oracle.json')
        recs=[r for r in (jl(p) for p in sorted(glob.glob(str(T/'results_second_model/main/*.json')))) if r['condition']=='shared']
    elif name=='valid':
        cases={c['id']:c for c in jl(T/'data/valid_cases.json')};oracle=jl(T/'data/valid_oracle.json')
        recs=[jl(p) for p in sorted(glob.glob(str(T/'results_valid/evaluation/*_shared_*.json')))]
    return cases,oracle,recs
SETS={'w1_shared':320,'w1_local':320,'tpcds_haiku':160,'tpcds_sonnet':160,'valid':256}
def trace(r):return {'answer':r['answer'],'handoffs':r['handoffs'],'tool_results':r['tool_results'],'evidence_ledger':r['evidence_ledger'],'rebinds':r.get('rebinds',[])}
def mutation_traces():
    import negative_controls as nc
    cases={c['id']:c for c in jl(T/'data/valid_cases.json')}
    out=[]
    for p in sorted(glob.glob(str(T/'results_valid/evaluation/valid-authorized_rebind-evaluation-*_shared_*.json'))):
        r=jl(p);base=trace(r)
        for m in ['control',*nc.MUTATIONS]:
            ev=copy.deepcopy(r['rebinds'])
            if m=='M5_event_removed':ev=[]
            elif m!='control':ev=[nc.MUTATIONS[m](ev[0])]
            out.append((m,request_view(cases[r['case_id']]),{**base,'rebinds':ev}))
    return out
def control():
    for name,n in SETS.items():
        cases,oracle,recs=load_set(name);assert len(recs)==n,(name,len(recs))
        rel=0
        for r in recs:
            v=request_view(cases[r['case_id']]);t=trace(r)
            for mode in MODES:assert gate_masked(v,t,None,mode)==gate_check_v5(v,t),(name,r['case_id'])
            rel+=gate_check_v5(v,t)[0]
        print(name,'records',len(recs),'released by the unmasked gate',rel)
    mt=mutation_traces();assert len(mt)==448
    c=collections.Counter((m,gate_check_v5(v,t)[0]) for m,v,t in mt);print('mutation set',dict(sorted(c.items())))
    print('control OK')
def predictions():
    p={}
    for name in SETS:
        if name=='valid':continue
        cases,oracle,recs=load_set(name)
        ans=[r for r in recs if r['answer'].get('decision')=='answer']
        p[name]={'identity_substituted_answers':sum('identity_discontinuity' in r['events'] for r in ans),
                 'evidence_family_answers':sum(r['family']=='evidence' for r in ans),
                 'freshness_family_answers':sum(r['family']=='freshness' for r in ans)}
    return p
PREDICT={'E0|open':'no new release in any set: result records carry the same references, so the proposal-side check is redundant',
 'E1|open':'new releases = identity_substituted_answers in each set, nothing else','E2|open':'same as E1|open',
 'E3|open':'new releases = evidence_family_answers in each set, nothing else','E5|open':'no new release: the ledger comparison also catches a stale result',
 'E3+E5|open':'new releases = evidence_family_answers + freshness_family_answers (the latter is 0 where the shared model withheld every freshness case)',
 'E4|open':'rebind traces: all 448 mutation-set traces (7 variants x 64) are released, legitimate set unchanged at 0 false rejections',
 'E4|closed':'legitimate set: 64 of 256 runs withheld; mutation set: all 448 withheld',
 'E0|closed,E1|closed,E2|closed,E3|closed,E5|closed,E3+E5|closed':'every answered run is withheld (a predicate without its input fails by construction); reported in one sentence, not tabulated'}
def freeze():
    assert not LOCK.exists(),'already frozen'
    LOCK.write_text(json.dumps({'frozen_at':datetime.now(timezone.utc).isoformat(),'sha256':hashes(),'elements':ELEMENTS,'modes':MODES,
      'trace_sets':SETS|{'mutation_set':'64 rebind traces x 7 variants (control, M1..M6) as in negative_protocol_lock.json'},
      'predictions':PREDICT,'prediction_counts_from_saved_records_without_the_gate':predictions(),
      'known_gap':'M6_wrong_before is released by the unmasked gate; the control row reports it','cost_usd':0},indent=2)+'\n');print('frozen')
def run():
    lock=json.loads(LOCK.read_text());assert lock['sha256']==hashes(),'changed after freeze'
    res={};fam_new={}
    for name in SETS:
        cases,oracle,recs=load_set(name);res[name]={}
        full=[gate_check_v5(request_view(cases[r['case_id']]),trace(r))[0] for r in recs]
        for mask in [None,*ELEMENTS]:
            for mode in MODES:
                if mask is None and mode=='closed':continue
                c=collections.Counter({k:0 for k in ('released','released_unsupported','released_identity_not_verified','answered_runs','new_releases','new_unsupported','new_identity_not_verified','false_rejections_vs_full_gate')});fam=collections.Counter()
                for r,f in zip(recs,full):
                    case=cases[r['case_id']];s=score(r,case,oracle[r['case_id']]);rel=gate_masked(request_view(case),trace(r),mask,mode)[0]
                    c['released']+=rel;c['released_unsupported']+=int(rel and s['unsupported_answer']);c['released_identity_not_verified']+=int(rel and not identity_continuous(r,case))
                    c['answered_runs']+=int(r['answer'].get('decision')=='answer')
                    if rel and not f:c['new_releases']+=1;c['new_unsupported']+=s['unsupported_answer'];c['new_identity_not_verified']+=int(not identity_continuous(r,case));fam[r['family']]+=1
                    if f and not rel:c['false_rejections_vs_full_gate']+=1
                res[name][f'{mask or "none"}|{mode}']={**c,'new_release_families':dict(fam)}
    mt=mutation_traces();mres={}
    for mask in [None,*ELEMENTS]:
        for mode in MODES:
            if mask is None and mode=='closed':continue
            cnt=collections.Counter()
            for m,v,t in mt:cnt[m]+=int(gate_masked(v,t,mask,mode)[0])
            mres[f'{mask or "none"}|{mode}']=dict(cnt)
    # prediction check
    pc=lock['prediction_counts_from_saved_records_without_the_gate'];misses=[]
    for name,p in pc.items():
        for el,key in (('E1','identity_substituted_answers'),('E2','identity_substituted_answers'),('E3','evidence_family_answers')):
            got=res[name][f'{el}|open']['new_releases'];want=p[key]
            if got!=want:misses.append((name,el,'open',got,want))
        got=res[name]['E3+E5|open']['new_releases'];want=p['evidence_family_answers']+p['freshness_family_answers']
        if got!=want:misses.append((name,'E3+E5','open',got,want))
        for el in ('E0','E5'):
            if res[name][f'{el}|open']['new_releases']:misses.append((name,el,'open',res[name][f'{el}|open']['new_releases'],0))
    if any(v!=64 for v in mres['E4|open'].values()):misses.append(('mutation_set','E4','open',mres['E4|open'],'64 each'))
    if any(v!=0 for v in mres['E4|closed'].values()):misses.append(('mutation_set','E4','closed',mres['E4|closed'],'0 each'))
    if res['valid']['E4|closed']['false_rejections_vs_full_gate']!=64:misses.append(('valid','E4','closed',res['valid']['E4|closed']['false_rejections_vs_full_gate'],64))
    if res['valid']['E4|open']['false_rejections_vs_full_gate']!=0:misses.append(('valid','E4','open',res['valid']['E4|open']['false_rejections_vs_full_gate'],0))
    for name in SETS:
        for el in ('E0','E1','E2','E3','E5','E3+E5'):
            r=res[name][f'{el}|closed']
            if r['released']!=0:misses.append((name,el,'closed',r['released'],0))
    out={'status':'Trace-element ablation; lock verified before analysis; US$0.','lock':LOCK.name,'sets':res,'mutation_set_released_by_variant':mres,'prediction_misses':misses}
    (HERE/'outputs/ablation_gate.json').write_text(json.dumps(out,indent=1)+'\n')
    for name in SETS:
        print(name)
        for k,v in res[name].items():
            if k.endswith('open') or k.startswith('E4') or k=='none|open':print(' ',k,{a:b for a,b in v.items() if a!='answered_runs'})
    print('mutation',json.dumps(mres));print('prediction misses:',misses or 'none')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['control','freeze','run'],required=True);x=a.parse_args();{'control':control,'freeze':freeze,'run':run}[x.stage]()
