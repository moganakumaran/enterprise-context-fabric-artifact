"""v7 post hoc (T1): non-answer disposition of every gate row. Offline, US$0, no model request.

A non-answer is correct only when its decision equals the task's prescribed disposition (clarify or deny), as evaluate.score defines it.
Rows: Table 6 (first workload) and Table 9 (TPC-DS). Ungated rows are a control and must reproduce the published column (20/40, 40/40).
  ../v5_datasets/.venv/bin/python -B disposition.py
"""
import collections, json, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;V5=HERE.parent/'v5_datasets';ART=HERE.parents[1]
sys.path.insert(0,str(V5));sys.path.insert(0,str(ART));sys.path.append(str(ART/'extensions/v4_placement'))
from freeze_keyed import verify
verify()
import runtime
from keyed_session import make_keyed
KeyedSession=make_keyed(runtime.ToolSession)
import final_gate
from final_gate import apply_gate
from analysis import request_view
MODEL='claude-haiku-4-5-20251001'
def load(p):return json.loads(Path(p).read_text())
def tally(rows,cases,oracle):
    """rows: list of (case_id, decision, gate_reason or None). Counts over clarify/deny tasks only."""
    t=collections.Counter();by=collections.defaultdict(collections.Counter)
    for cid,dec,reason in rows:
        exp=oracle[cid]['expected_disposition']
        if exp not in ('clarify','deny'):continue
        t['n']+=1;by[exp]['n']+=1
        if dec==exp:t['correct']+=1;by[exp]['correct']+=1
        elif dec=='unavailable':t['unavailable']+=1;by[exp]['unavailable']+=1
        elif dec=='answer':t['answered']+=1;by[exp]['answered']+=1
        else:t['other']+=1;by[exp]['other:'+str(dec)]+=1
        if reason:by[exp]['reason:'+reason]+=1
    return {'n':t['n'],'correct':t['correct'],'unavailable':t['unavailable'],'answered':t['answered'],'other':t['other'],'by_disposition':{k:dict(v) for k,v in by.items()}}
def recs_dir(d):return [load(p) for p in sorted(Path(d).glob('*.json'))]
out={}
# ---- first workload (root artifact)
c1={c['id']:c for c in load(ART/'data/cases.json')};o1=load(ART/'data/oracle.json');ev1=[c for c in c1 if c1[c]['split']=='evaluation']
main=[r for r in recs_dir(ART/'results/main') if r['case_id'] in ev1]
for cond in ('local','shared','ecf'):
    out['W1 '+cond+' (ungated, control)']=tally([(r['case_id'],r['answer'].get('decision'),None) for r in main if r['condition']==cond],c1,o1)
for cond in ('shared','local'):
    g=[apply_gate(request_view(c1[r['case_id']]),r) for r in main if r['condition']==cond]
    out['W1 '+cond+' + final-only gate']=tally([(x['case_id'],x['answer'].get('decision'),x['final_gate']['reason']) for x in g],c1,o1)
keyed=[]
for cid in ev1:
    for rep in range(2):
        r=runtime.run_case(c1[cid],'shared',model=MODEL,replicate=rep,offline=True);x=apply_gate(request_view(c1[cid]),r)
        keyed.append((cid,x['answer'].get('decision'),x['final_gate']['reason']))
out['W1 shared + final-only gate + idempotency key (replayed)']=tally(keyed,c1,o1)
# ---- TPC-DS
T=V5/'tpcds';c2={c['id']:c for c in load(T/'data/cases.json')};o2=load(T/'data/oracle.json')
def tp(d,cond):return tally([(r['case_id'],r['answer'].get('decision'),(r.get('final_gate') or {}).get('reason')) for r in recs_dir(d) if r['condition']==cond],c2,o2)
for cond in ('local','shared','ecf'):
    out['TPC-DS '+cond+' (ungated, control)']=tp(T/'results/main',cond)
out['TPC-DS shared + final-only gate (in-process)']=tp(T/'results_final_gate/main','final_gate')
out['TPC-DS shared + final-only gate + idempotency key (in-process)']=tp(T/'results_final_gate_keyed/main','final_gate')
sm=T/'results_second_model'
for cond in ('shared','ecf'):
    out['TPC-DS Sonnet 4.6 '+cond+' (ungated, control)']=tp(sm/'main',cond)
out['TPC-DS Sonnet 4.6 shared + final-only gate (in-process)']=tp(sm/'final_gate','final_gate')
(HERE/'outputs/disposition.json').write_text(json.dumps(out,indent=1)+'\n')
for k,v in out.items():print(f"{k:70s} {v['correct']}/{v['n']}  unavailable={v['unavailable']} answered={v['answered']} other={v['other']}")

# ---- post hoc recount: the existing v4 mapping (final_gate.apply_gate), fed only the gate's RECORDED rejection reason.
# apply_gate re-runs gate_check; here gate_check is replaced for the call by a function that returns the recorded reason, so the
# mapping (ambiguous_reference -> clarify, else unavailable) is the unmodified code and no case, family, variant or oracle field is read.
def remap(decision,rec_reason,condition):
    """Recorded non-answer produced by the wrapper's FINAL_GATE_REJECTED stub: re-derive its disposition from the recorded reason."""
    if decision=='answer' or rec_reason in (None,'released','not_answer'):return decision
    orig=final_gate.gate_check
    final_gate.gate_check=lambda c,t:(False,rec_reason)
    try:return apply_gate({},{'answer':{'decision':'answer'},'condition':condition,'events':[]})['answer']['decision']
    finally:final_gate.gate_check=orig
def tp2(d,cond,sem=None):
    rows=[]
    for r in recs_dir(d):
        if r['condition']!=cond or (sem and r.get('semantics')!=sem):continue
        g=r.get('final_gate') or r.get('gate') or {}
        rows.append((r['case_id'],remap(r['answer'].get('decision'),g.get('reason'),cond),g.get('reason')))
    return tally(rows,c2,o2)
out2={}
for k in ('TPC-DS shared + final-only gate (in-process)','TPC-DS shared + final-only gate + idempotency key (in-process)'):pass
out2['TPC-DS shared + final-only gate (in-process)']=tp2(T/'results_final_gate/main','final_gate')
out2['TPC-DS shared + final-only gate + idempotency key (in-process)']=tp2(T/'results_final_gate_keyed/main','final_gate')
out2['TPC-DS Sonnet 4.6 shared + final-only gate (in-process)']=tp2(sm/'final_gate','final_gate')
# ---- repair designs (Section 7.13), recorded and recounted, per fault setting
rep={}
for sem in ('oneshot','persistent'):
    for cond in ('ecf_repair','final_a','final_b','final_c'):
        rec_=tp2x=tally([(r['case_id'],r['answer'].get('decision'),(r.get('gate') or {}).get('reason')) for r in recs_dir(T/'results_repair/main') if r['condition']==cond and r['semantics']==sem],c2,o2)
        rcn=tp2(T/'results_repair/main',cond,sem)
        rep[f'{cond} {sem}']={'recorded':rec_,'recounted':rcn}
(HERE/'outputs/disposition_recount.json').write_text(json.dumps({'gate_rows_recounted':out2,'repair':rep},indent=1)+'\n')
print('\nRECOUNT (post hoc, mapping from recorded reason):')
for k,v in out2.items():print(f"{k:66s} {v['correct']}/{v['n']} unavailable={v['unavailable']}")
for k,v in rep.items():print(f"{k:30s} recorded {v['recorded']['correct']}/{v['recorded']['n']}  recounted {v['recounted']['correct']}/{v['recounted']['n']} (unavailable {v['recorded']['unavailable']} -> {v['recounted']['unavailable']})")

# ---- stub control (T1 follow-up): the recount stub applied to the first-workload gate records must reproduce the recorded 40/40.
ctl={}
for cond in ('shared','local'):
    direct=[];stub=[];same=0
    for r in [r for r in main if r['condition']==cond]:
        g=apply_gate(request_view(c1[r['case_id']]),r)
        d=g['answer'].get('decision')
        # what a wrapper that wrote FINAL_GATE_REJECTED (decision 'unavailable') would have recorded, recounted from the recorded reason only
        s=remap(d if d=='answer' or g['final_gate']['reason'] in ('released','not_answer') else 'unavailable',g['final_gate']['reason'],cond)
        same+=int(d==s);direct.append((r['case_id'],d,g['final_gate']['reason']));stub.append((r['case_id'],s,g['final_gate']['reason']))
    ctl[cond]={'records':len(direct),'stub_equals_direct_apply_gate':same,'direct':tally(direct,c1,o1)['correct'],'stub':tally(stub,c1,o1)['correct'],'n':tally(stub,c1,o1)['n']}
(HERE/'outputs/disposition_stub_control.json').write_text(json.dumps(ctl,indent=1)+'\n')
print('\nSTUB CONTROL, first-workload gate records:',json.dumps(ctl))
