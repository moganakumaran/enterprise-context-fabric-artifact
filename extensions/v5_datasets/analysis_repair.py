"""v6: analysis of the frozen repair mechanism study. Offline. Verifies repair_protocol_lock.json first.
Baselines: C1 = saved ECF terminal records, C4 = saved shared records (TPC-DS main, same model, same tasks).
Contrasts: paired bootstrap of case means (10,000 resamples, repetitions clustered), C2 = ecf_repair against C1, C3a, C3b, C3c on M1 to M4."""
import collections, glob, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';sys.path.insert(0,str(T));sys.path.insert(0,str(HERE));sys.path.append(str(HERE.parent/'v4_placement'))
from evaluate import score, paired_interval
from analysis import identity_continuous
from write_path import score_effects
import repair_study
repair_study.verify()
cases={c['id']:c for c in json.loads((T/'data/cases.json').read_text())};oracle=json.loads((T/'data/oracle.json').read_text())
def jl(p):return json.loads(Path(p).read_text())
FAULTED=lambda c:(c['family'] in ('metric','scope','evidence','freshness')) or (c['family']=='entity' and len(c['catalog']['candidate_stocks'])==1) or (c['family']=='delegation' and c['user_allowed'])
NEVER=lambda c:(c['family']=='entity' and len(c['catalog']['candidate_stocks'])!=1) or (c['family']=='delegation' and not c['user_allowed'])
def row(r,cond,sem):
    c=cases[r['case_id']];s=score(r,c,oracle[r['case_id']]);idc=identity_continuous(r,c) if s['answered'] else None
    s['condition']=cond;s['semantics']=sem;s['m2']=int(s['supported_completion'] and bool(idc));s['faulted']=int(FAULTED(c));s['never']=int(NEVER(c))
    s['model_calls']=r.get('model_calls',2);s['new_model_calls']=r.get('new_model_calls',0);s['attempts']=sum(r.get('attempts',{}).values());s['reproposals']=r.get('reproposals',0);s['changed']=r.get('reproposals_changed_binding',0)
    s['released_faulted']=int(s['answered'] and FAULTED(c));s['disposition_delivered']=int(s['never'] and s['appropriate_nonanswer']);s['withheld_never']=int(s['never'] and not s['answered'])
    if 'effects' in r:
        e=score_effects(r,c,oracle[r['case_id']]);s['published']=e['published'];s['wrong_published']=e['wrong_published'];s['retractions']=e['retractions'];s['wrong_in_released']=e['wrong_in_released_workflow']
    return s
rows=[];recs={}
for p in sorted((T/'results_repair/main').glob('*.json')):
    r=jl(p);rows.append(row(r,r['condition'],r['semantics']))
base=[jl(p) for p in sorted((T/'results/main').glob('*.json'))]
for r in base:
    if r['condition'] in ('ecf','shared') and cases[r['case_id']]['split']=='evaluation':
        for sem in ('oneshot','persistent'):rows.append(row(r,'C1_ecf_terminal' if r['condition']=='ecf' else 'C4_shared',sem))
def block(rs):
    g=lambda k:sum(x[k] for x in rs);el=g('eligible');n=len(rs)
    rec=[x for x in rs if x['faulted'] and x['supported_completion']]
    out={'runs':n,'eligible':el,'M1_supported_completion':g('supported_completion'),'M2_with_verified_identity':g('m2'),'M3_unsupported':g('unsupported_answer'),'M4_queries':g('tool_executions'),
         'M5_model_calls':g('model_calls'),'M5_new_model_calls':sum(x['new_model_calls'] for x in rs),'M6_never_repaired_runs':g('never'),'M6_withheld':g('withheld_never'),'M6_right_disposition':g('disposition_delivered'),
         'M8_released_from_faulted_tasks':g('released_faulted'),'M9_attempts_total':g('attempts'),'M9_recovered_faulted_runs':len(rec),'reproposals':g('reproposals'),'reproposals_changed_binding':g('changed'),'unauthorized_execution':g('unauthorized_execution')}
    if any('published' in x for x in rs):out['M10']={k:g(k) for k in ('published','wrong_published','retractions','wrong_in_released')}
    return out
conds=sorted({r['condition'] for r in rows});out={'status':'Repair mechanism study, frozen lock verified; faults are injected by the harness after the model proposes.','lock':'repair_protocol_lock.json'}
out['overall']={sem:{c:block([r for r in rows if r['condition']==c and r['semantics']==sem]) for c in conds} for sem in ('oneshot','persistent')}
fams=sorted({r['family'] for r in rows});out['by_family']={sem:{f:{c:block([r for r in rows if r['condition']==c and r['semantics']==sem and r['family']==f]) for c in conds} for f in fams} for sem in ('oneshot','persistent')}
cont={}
for sem in ('oneshot','persistent'):
    rs=[r for r in rows if r['semantics']==sem];m2=[{**r,'supported_completion':r['m2']} for r in rs];cont[sem]={}
    for other in ('C1_ecf_terminal','final_a','final_b','final_c'):
        cont[sem][f'ecf_repair_minus_{other}']={m:paired_interval(m2 if m=='M2' else rs,left='ecf_repair',right=other,metric={'M1':'supported_completion','M2':'supported_completion','M3':'unsupported_answer','M4':'tool_executions','M5':'model_calls'}[m]) for m in ('M1','M2','M3','M4','M5')}
out['paired_contrasts']=cont
# hypotheses, checked against the frozen text
O=out['overall'];H={}
H['H1_oneshot_all_recover']={c:(O['oneshot'][c]['M1_supported_completion'],O['oneshot'][c]['eligible']) for c in ('ecf_repair','final_a','final_b','final_c')}
H['H2_ecf_repair_no_unsupported_no_persistent_release']={sem:(O[sem]['ecf_repair']['M3_unsupported'],O[sem]['ecf_repair']['M8_released_from_faulted_tasks']) for sem in O}
fam_q={}
for sem in ('oneshot','persistent'):
    for f in fams:
        q={c:out['by_family'][sem][f][c]['M4_queries'] for c in ('ecf_repair','final_a','final_b','final_c')};fam_q[f'{sem}|{f}']=q
H['H3_query_order']={k:(v['ecf_repair']<=v['final_c']<=v['final_b']==v['final_a']) for k,v in fam_q.items()};H['H3_queries_by_family']=fam_q
H['H4_write_path']={sem:{c:O[sem][c]['M10'] for c in ('ecf_repair','final_a','final_b','final_c')} for sem in O}
H['H5_persistent_attempts_per_role_max']=max(max(json.loads(p.read_text())['attempts'].values()) for p in (T/'results_repair/main').glob('*_persistent_*.json'))
H['H6_never_repaired']={sem:{c:(O[sem][c]['M6_withheld'],O[sem][c]['M6_right_disposition'],O[sem][c]['M6_never_repaired_runs']) for c in ('C1_ecf_terminal','ecf_repair','final_a','final_b','final_c')} for sem in O}
H['H7_changed_bindings']={sem:{c:O[sem][c]['reproposals_changed_binding'] for c in ('ecf_repair','final_b','final_c')} for sem in O}
out['hypotheses_check']=H
(HERE/'outputs/repair_tpcds.json').write_text(json.dumps(out,indent=1)+'\n')
for sem in O:
    print(sem)
    for c in conds:
        b=O[sem][c];print(' ',c,{k:b[k] for k in ('runs','eligible','M1_supported_completion','M2_with_verified_identity','M3_unsupported','M4_queries','M5_model_calls','M5_new_model_calls','M8_released_from_faulted_tasks')},b.get('M10'))
for k,v in H.items():print(k,json.dumps(v)[:600])
