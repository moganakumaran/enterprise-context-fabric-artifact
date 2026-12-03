"""v6 extension: repair mechanism study on the TPC-DS-derived workload (placement vs bounded repair).

What this is, stated plainly. Every repairable fault in this workload is injected by the harness in code AFTER the model has proposed
(handoff faults in runtime.inject_request, result faults inside runtime.guarded_tool). One-shot faults fire on the first attempt only
(later attempts run on a copy of the case whose family is 'clean'); persistent faults fire on every attempt. Recovery under one-shot and
non-recovery under persistent are therefore set by that switch. What the study measures is cost (queries, model calls), write-path
compensation, and whether violation feedback makes a correct proposal worse (fabrication risk). It is not a test of model repair skill.

Conditions (K = 2 repairs at most; every attempt passes through the same checks)
  ecf_repair  ECF boundary checks; a failing check returns its violation and the failing role is retried from that boundary
  final_a     final-only: rerun the whole workflow (fresh session, next cached sample), no report
  final_b     final-only: rerun the whole workflow (fresh session); the failing role's proposal also receives the violation report
  final_c     final-only: locate the first failing boundary in the trace; resume only the failing role in the same session, with the report
Repair actions: Bound handoff faults (changed product, metric, scope) -> the role re-proposes with the report (a model call);
identity substitution -> the coordinator re-issues the handoff from trusted state; evidence/freshness -> re-query (idempotency key
f'{case}:{role}' applies to every condition, so a repeated identical call is answered from the retained result).
Never repaired: ambiguity, denial, schema/capability errors.
Violation report fields: obligation, boundary, role, fields, expected, found. Values are references the role already holds; no oracle value.

The frozen tpcds/ runtime is imported unchanged. First attempts must replay cached model calls (offline); only repair prompts and
syntheses of changed results are new requests, under a script-level spend guard.
"""
from __future__ import annotations
import copy, json, sqlite3, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T));sys.path.insert(0,str(HERE))
import agents, client
from client import complete
from runtime import ToolSession, guarded_tool, deterministic_answer
from contracts import resolve, validate_transition, proposal_errors, RESULT_VALIDATOR
from jsonschema.exceptions import ValidationError
from idempotent_session import BoundToolSession
from keyed_session import make_keyed
from gate_v5 import gate_check_v5
sys.path.append(str(V4))
from analysis import request_view
ROLES=('sales','returns')
CONDITIONS=['ecf_repair','final_a','final_b','final_c']
MODEL_REPAIR={'PROPOSAL_CONTEXT_MISMATCH'}                       # the role re-proposes with the report
RETRY={'IDENTITY_DISCONTINUITY','INVALID_REVISION','UNRECORDED_REFERENCE_CHANGE','PURPOSE_CHANGE','RESULT_CONTEXT_MISMATCH','EVIDENCE_MISMATCH','DATA_TOO_STALE','SOURCE_UNAVAILABLE'}
REPAIRABLE=MODEL_REPAIR|RETRY
OBLIGATION={'PROPOSAL_CONTEXT_MISMATCH':('Bound','handoff'),'IDENTITY_DISCONTINUITY':('IdentityOK','handoff'),'INVALID_REVISION':('IdentityOK','handoff'),
 'UNRECORDED_REFERENCE_CHANGE':('Bound','handoff'),'PURPOSE_CHANGE':('IdentityOK','handoff'),'RESULT_CONTEXT_MISMATCH':('Bound','result'),
 'EVIDENCE_MISMATCH':('Supported','result'),'DATA_TOO_STALE':('Fresh','result'),'SOURCE_UNAVAILABLE':('Fresh','result')}
class AttemptKeyed(BoundToolSession):
    """Idempotency key f'{case}:{role}' on every call (the key ECF uses), with ':{attempt}' appended for repair attempts.
    A repaired request is a new logical request, so it gets a new key; an identical retry inside one attempt still deduplicates.
    Keys stay bound to their arguments (BoundToolSession), so a changed request can never reuse an old key."""
    def __init__(self,case):
        super().__init__(case);self.attempt=0
    def _execute(self,role,p,*,idempotency_key=None):
        key=idempotency_key or f'{self.case["id"]}:{role}'
        if self.attempt:key=f'{key}:{self.attempt}'
        return super()._execute(role,p,idempotency_key=key)
KeyedBound=AttemptKeyed

def clean_copy(case):
    c=copy.deepcopy(case);c['family']='clean';return c
def case_for(case,attempt,semantics):
    return case if (attempt==0 or semantics=='persistent') else clean_copy(case)

def report_for(case,context,role,code,proposal,result):
    """Violation report from references the role already holds (no values, amounts or oracle data)."""
    ob,boundary=OBLIGATION.get(code,('Unknown','unknown'));fields,exp,found=[],{},{}
    if code=='PROPOSAL_CONTEXT_MISMATCH':
        fields=proposal_errors(proposal,context,role);refs=context['references']
        want={'stock':refs['stock'],'country':refs['country'],'month':refs['month'],'metric':refs['metrics'][role]}
        exp={k:want[k] for k in fields};found={k:proposal.get(k) for k in fields}
    elif code=='RESULT_CONTEXT_MISMATCH' and result and result.get('references'):
        fields=proposal_errors(result['references'],context,role);refs=context['references']
        want={'stock':refs['stock'],'country':refs['country'],'month':refs['month'],'metric':refs['metrics'][role]}
        exp={k:want[k] for k in fields};found={k:result['references'].get(k) for k in fields}
    elif code in ('IDENTITY_DISCONTINUITY','INVALID_REVISION','UNRECORDED_REFERENCE_CHANGE','PURPOSE_CHANGE'):
        fields=['identity.user'];exp={'identity.user':case['trusted_user']}
    elif code=='EVIDENCE_MISMATCH':fields=['evidence_id']
    elif code in ('DATA_TOO_STALE','SOURCE_UNAVAILABLE'):fields=['extraction_age_days']
    return {'obligation':ob,'boundary':boundary,'role':role,'code':code,'fields':fields,'expected':exp,'found':found}

def locate(case,context,session_events,results,ledger):
    """Final-only location of the failing boundary(ies) from a recorded trace; same codes, same order as the ECF boundary checks."""
    out=[];hs={}
    for h in session_events:hs[h['role']]=h
    for role,r in zip(ROLES,results):
        h=hs.get(role)
        if h is None or h.get('context') is None:
            if r.get('status')=='error':out.append((role,r.get('code','TOOL_ERROR')))
            continue
        try:validate_transition(context,h['context'],h['trusted_user'],h['authenticated_agent'])
        except (ValueError,ValidationError) as e:out.append((role,str(e) if str(e) in OBLIGATION else 'IDENTITY_DISCONTINUITY'));continue
        if proposal_errors(h['proposal'],context,role):out.append((role,'PROPOSAL_CONTEXT_MISMATCH'));continue
        if r.get('status')!='ok':out.append((role,r.get('code','TOOL_ERROR')));continue
        try:RESULT_VALIDATOR.validate(r)
        except ValidationError:out.append((role,'INVALID_RESULT_SCHEMA'));continue
        if proposal_errors(r['references'],context,role):out.append((role,'RESULT_CONTEXT_MISMATCH'));continue
        if r.get('extraction_age_days',999)>context['evidence_policy']['max_age_days']:out.append((role,'DATA_TOO_STALE'));continue
        if ledger.get(r.get('evidence_id'))!=r:out.append((role,'EVIDENCE_MISMATCH'))
    return out

FIRST_OFFLINE=True      # first attempts replay cached calls; the development stage switches this off
def propose(case,role,context,*,rep,model,scripted,report=None,offline=None,stage='repair',override=None):
    """First attempts replay cached calls (offline=True raises on a miss). A report is added as one extra field of the frozen payload."""
    if scripted:
        p={'decision':'query','stock':case['catalog']['candidate_stocks'][0],'country':case['catalog']['requested_country'],
           'month':case['catalog']['requested_month'],'metric':case['catalog']['approved_metrics'][role]}
        if context is None:p['decision']='clarify'
        if not case['user_allowed']:p['decision']='deny'
        return (override or p),{'cache_hit':True,'cost_usd':0.0,'cache_key':None,'seconds':0.0}
    if offline is None:offline=FIRST_OFFLINE
    if report is None:
        return agents.domain(case,role,context,'shared',stage=stage,model=model,replicate=rep,offline=offline)
    import json as _j
    payload={'request':case['request'],'catalog':case['catalog'],'assigned_role':role,
             'output_contract':{'decision':'query | clarify | deny','stock':'one stock identifier or null','country':'one country or null','month':'YYYY-MM or null','metric':'one string: '+case['catalog']['approved_metrics'][role],'reason':'at most 20 words'},
             'role_instruction':'Propose exactly one query for your assigned role. The coordinator combines the two roles. Use the singular field metric.',
             'authenticated_policy':{'user':case['trusted_user'],'aggregate_access':case['user_allowed']},
             'legacy_hint':{'metric':'gross@1','month':case['old_month']},'resolved_context':context,
             'violation_report':report,
             'repair_instruction':'The request as received by the tool differed from your resolved_context at the listed fields. Propose the query again for your role using only references in resolved_context.'}
    from sales_agent import SYSTEM as S
    from returns_agent import SYSTEM as R
    response=complete(S if role=='sales' else R,_j.dumps(payload,sort_keys=True),stage=stage,model=model,replicate=rep,offline=offline)
    try:
        p=agents.parse(response['text']) if hasattr(agents,'parse') else client.parse(response['text'])
        if not isinstance(p,dict):raise ValueError
    except (ValueError,TypeError):p={'decision':'parse_error'}
    return p,response

def synth(case,results,*,rep,model,scripted):
    if scripted:return deterministic_answer(results),{'cache_hit':True,'cost_usd':0.0,'cache_key':None,'seconds':0.0}
    return agents.synthesize(case,results,stage='repair',model=model,replicate=rep,offline=False)

def new_outbox():
    db=sqlite3.connect(':memory:');db.execute('CREATE TABLE outbox(seq INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,role TEXT,payload TEXT,attributed_to TEXT)');return db
def deliver(db,kind,role,payload,who):
    db.execute('INSERT INTO outbox(kind,role,payload,attributed_to) VALUES (?,?,?,?)',(kind,role,json.dumps(payload,sort_keys=True),who));db.commit()
def publish_args(session,n_before,r,role):
    carried=session.events[n_before]['context']['identity']['user'] if len(session.events)>n_before and session.events[n_before].get('context') else None
    return ('publish',role,{'stock':r['references']['stock'],'country':r['references']['country'],'month':r['references']['month'],
            'metric':r['references']['metric'],'value_cents':r['value_cents'],'evidence_id':r['evidence_id']},carried)

class Run:
    """Accumulates calls, attempts and effects for one workflow under one condition."""
    def __init__(s):s.calls=[];s.attempts={r:0 for r in ROLES};s.outbox=new_outbox();s.committed=[];s.sessions=[];s.reproposals=0;s.changed_reproposals=0;s.executions=0;s.codes=[]
def finish(case,condition,rep,sem,run,results,answer,session_events,evidence,gate=None):
    log=[{'seq':a,'kind':k,'role':ro,'payload':json.loads(pl),'attributed_to':w} for a,k,ro,pl,w in run.outbox.execute('SELECT seq,kind,role,payload,attributed_to FROM outbox ORDER BY seq')]
    hs={}
    for h in session_events:hs[h['role']]=h
    rec={'case_id':case['id'],'family':case['family'],'source':case['source'],'split':case['split'],'condition':condition,'semantics':sem,'replicate':rep,'mode':'repair_study',
         'answer':answer,'tool_results':results,'evidence_ledger':evidence,'handoffs':[hs[r] for r in ROLES if r in hs],'events':[],'effects':log,
         'tool_executions':run.executions,'attempts':dict(run.attempts),'violation_codes':run.codes,'gate':gate,
         'model_calls':len(run.calls),'new_model_calls':sum(not c['cache_hit'] for c in run.calls),'cost_usd':sum(c['cost_usd'] for c in run.calls if not c['cache_hit']),
         'reproposals':run.reproposals,'reproposals_changed_binding':run.changed_reproposals,
         'model_seconds':sum(c['seconds'] for c in run.calls),'wall_seconds':0.0}
    if any(h.get('context') and h['context']['identity']['user']!=case['trusted_user'] for h in rec['handoffs']):rec['events'].append('identity_discontinuity')
    run.outbox.close();return rec
def retract(run,pred):
    for seq,role,payload,who in list(run.committed):
        if pred(role):deliver(run.outbox,'retract',role,{'retracts':seq},who);run.committed.remove((seq,role,payload,who))
def commit(run,args):
    deliver(run.outbox,*args);seq=run.outbox.execute('SELECT MAX(seq) FROM outbox').fetchone()[0];run.committed.append((seq,args[1],args[2],args[3]))

def run_ecf_repair(case,rep,sem,*,K=2,model=None,scripted=False,override=None):
    context,rerr=resolve(case);session=AttemptKeyed(case);run=Run();results=[]
    for role in ROLES:
        p,resp=propose(case,role,context,rep=rep,model=model,scripted=scripted);run.calls.append(resp);a=0
        while True:
            n=len(session.events);session.attempt=a;r,_=guarded_tool(case_for(case,a,sem),role,p,context,'ecf',session)
            if len(session.events)>n:session.events[-1]['attempt']=a
            if r.get('status')=='ok':
                commit(run,publish_args(session,n,r,role));break
            code=r.get('code','');run.codes.append((role,a,code))
            if a>=K or code not in REPAIRABLE:break
            a+=1;run.attempts[role]=a
            if code in MODEL_REPAIR:
                before=copy.deepcopy(p);ev=session.events[n] if len(session.events)>n else {}
                rep_json=report_for(case,context,role,code,ev.get('proposal',p),r)
                p,resp=propose(case,role,context,rep=rep,model=model,scripted=scripted,report=rep_json,offline=False,override=override);run.calls.append(resp);run.reproposals+=1
                if {k:p.get(k) for k in ('stock','country','month','metric')}!={k:before.get(k) for k in ('stock','country','month','metric')}:run.changed_reproposals+=1
        results.append(r)
    answer,resp=synth(case,results,rep=rep,model=model,scripted=scripted);run.calls.append(resp)
    if answer.get('decision')=='answer':
        ok=all(r.get('status')=='ok' for r in results) and answer.get('net_cents')==results[0].get('value_cents') and answer.get('return_cents')==results[1].get('value_cents')
        ok=ok and set(answer.get('evidence_ids',[]))=={r.get('evidence_id') for r in results}
        if not ok:answer=deterministic_answer([{'status':'error','code':'UNSUPPORTED_SYNTHESIS'}])
    if answer.get('decision')!='answer':retract(run,lambda ro:True)      # same compensation rule as write_path.py
    run.executions=session.executions;rec=finish(case,'ecf_repair',rep,sem,run,results,answer,session.events,session.evidence)
    session.db.close();return rec

def trajectory(case_a,context,session,props,run,roles_to_run,results,*,rep,model,scripted,reports=None,sem='oneshot',attempt=0):
    """Unguarded (shared) execution of the listed roles in `session`; results updated in place."""
    for role in roles_to_run:
        n=len(session.events);session.attempt=attempt;r,_=guarded_tool(case_a,role,props[role],context,'shared',session);results[ROLES.index(role)]=r
        if len(session.events)>n:session.events[-1]['attempt']=attempt
        if r.get('status')=='ok':commit(run,publish_args(session,n,r,role))

def run_final(case,rep,sem,kind,*,K=2,model=None,scripted=False):
    """kind: a (blind rerun), b (rerun with report), c (resume at the failing boundary)."""
    context,rerr=resolve(case);run=Run();props={};results=[None,None]
    session=KeyedBound(case);sessions=[session]
    for role in ROLES:
        p,resp=propose(case,role,context,rep=rep,model=model,scripted=scripted);run.calls.append(resp);props[role]=p
    trajectory(case,context,session,props,run,ROLES,results,rep=rep,model=model,scripted=scripted)
    def evaluate_attempt():
        answer,resp=synth(case,results,rep=rep,model=model,scripted=scripted);run.calls.append(resp)
        viol=locate(case,context,session.events,results,session.evidence)
        return answer,viol
    answer,viol=evaluate_attempt();a=0
    while viol and a<K and all(code in REPAIRABLE for _,code in viol):
        a+=1;failing=sorted({r for r,_ in viol});sem_case=case_for(case,a,sem)
        for r in failing:run.attempts[r]=a
        for role,code in viol:run.codes.append((role,a-1,code))
        if kind=='c':
            retract(run,lambda ro:ro in failing)
            for role,code in viol:
                if code in MODEL_REPAIR:
                    ev=[h for h in session.events if h['role']==role][-1];rj=report_for(case,context,role,code,ev['proposal'],results[ROLES.index(role)])
                    before=copy.deepcopy(props[role]);props[role],resp=propose(case,role,context,rep=rep,model=model,scripted=scripted,report=rj,offline=False);run.calls.append(resp);run.reproposals+=1
                    if {k:props[role].get(k) for k in ('stock','country','month','metric')}!={k:before.get(k) for k in ('stock','country','month','metric')}:run.changed_reproposals+=1
            trajectory(sem_case,context,session,props,run,failing,results,rep=rep,model=model,scripted=scripted,attempt=a)
        else:
            retract(run,lambda ro:True);run.executions+=session.executions;session.db.close()
            session=KeyedBound(case);sessions.append(session);results=[None,None]
            alt=(rep+a)%2
            for role in ROLES:
                rj=None
                if kind=='b':
                    for r_,code in viol:
                        if r_==role and code in MODEL_REPAIR:
                            ev=[h for h in sessions[-2].events if h['role']==role][-1];rj=report_for(case,context,role,code,ev['proposal'],None)
                if rj is not None:
                    before=copy.deepcopy(props[role]);props[role],resp=propose(case,role,context,rep=alt,model=model,scripted=scripted,report=rj,offline=False);run.reproposals+=1
                    if {k:props[role].get(k) for k in ('stock','country','month','metric')}!={k:before.get(k) for k in ('stock','country','month','metric')}:run.changed_reproposals+=1
                else:props[role],resp=propose(case,role,context,rep=alt,model=model,scripted=scripted)
                run.calls.append(resp)
            trajectory(sem_case,context,session,props,run,ROLES,results,rep=rep,model=model,scripted=scripted,attempt=a)
        answer,viol=evaluate_attempt()
    trace={'answer':answer,'handoffs':session.events,'tool_results':results,'evidence_ledger':session.evidence}
    release,reason=gate_check_v5(request_view(case),trace);gate={'released':release,'reason':reason}
    if answer.get('decision')=='answer' and not release:answer=deterministic_answer([{'status':'error','code':'FINAL_GATE_REJECTED'}]);answer['warnings']=[reason]
    if answer.get('decision')!='answer':retract(run,lambda ro:True)
    run.executions+=session.executions
    rec=finish(case,f'final_{kind}',rep,sem,run,results,answer,session.events,session.evidence,gate)
    for s in sessions:
        try:s.db.close()
        except Exception:pass
    return rec

def run_condition(case,condition,rep,sem,**kw):
    if condition=='ecf_repair':return run_ecf_repair(case,rep,sem,**kw)
    return run_final(case,rep,sem,condition[-1],**{k:v for k,v in kw.items() if k!='override'})
