"""Local runtime and separately callable tool adapters. Ground truth is not imported."""
from __future__ import annotations
import copy, json, re, sqlite3, time
from pathlib import Path
import agents
from contracts import resolve, delegate, validate_transition, proposal_errors, fingerprint, ARGS_VALIDATOR, RESULT_VALIDATOR
from jsonschema.exceptions import ValidationError
ROOT=Path(__file__).resolve().parent
CONDITIONS=['local','shared','ecf','no_context','no_identity','no_evidence']

def amount_query(db,source,stock,country,month,metric):
    if metric not in ['net@2','returns@1','gross@1'] or not re.fullmatch(r'\d{4}-\d{2}',str(month)):
        raise ValueError('INVALID_TOOL_PARAMETER')
    expr={'net@2':'SUM(quantity * price_cents)', 'returns@1':'SUM(CASE WHEN quantity < 0 THEN -quantity * price_cents ELSE 0 END)',
          'gross@1':'SUM(CASE WHEN quantity > 0 THEN quantity * price_cents ELSE 0 END)'}[metric]
    row=db.execute(f'SELECT COALESCE({expr},0),COUNT(*) FROM transactions WHERE source=? AND stock=? AND country=? AND substr(day,1,7)=?',(source,stock,country,month)).fetchone()
    return int(row[0]),int(row[1])

class ToolSession:
    def __init__(self,case):
        self.case=case;self.evidence={};self.events=[];self.executions=0;self.memo={}
        self.db=sqlite3.connect(f'file:{ROOT / "data/transactions.sqlite"}?mode=ro',uri=True)

    def sales_adapter(self,request,**kw):return self._execute('sales',request,**kw)
    def returns_adapter(self,stock,country,month,metric,**kw):
        return self._execute('returns',dict(stock=stock,country=country,month=month,metric=metric),**kw)

    def _execute(self,role,p,*,idempotency_key=None):
        # The trusted user and authenticated module identity are out-of-band.
        # Supplied context strings never authorize a call, in any condition.
        if not self.case['user_allowed']:return {'status':'error','code':'UNAUTHORIZED'}
        ARGS_VALIDATOR.validate({k:p.get(k) for k in ['stock','country','month','metric']})
        if p['metric'] not in {'sales':['net@2','gross@1'],'returns':['returns@1']}[role]:return {'status':'error','code':'UNAUTHORIZED_CAPABILITY'}
        if idempotency_key in self.memo:return copy.deepcopy(self.memo[idempotency_key])
        self.executions+=1
        value,rows=amount_query(self.db,self.case['source'],p.get('stock'),p.get('country'),p.get('month'),p.get('metric'))
        eid=f'{self.case["id"]}:{role}:{self.executions}'
        result={'status':'ok','role':role,'value_cents':value,'rows':rows,'references':{k:p[k] for k in ['stock','country','month','metric']},
                'currency':self.case['catalog']['currency'],'evidence_id':eid,'query_id':fingerprint({'source':self.case['source'],**p})[:20],
                'source_asset':self.case['source']+'.transactions','producer':role,'extraction_age_days':0,'warnings':[]}
        self.evidence[eid]=copy.deepcopy(result)
        if idempotency_key:self.memo[idempotency_key]=copy.deepcopy(result)
        return result

def inject_request(case,role,p,child):
    """Controlled handoff faults are independent of condition and model output."""
    p=copy.deepcopy(p);child=copy.deepcopy(child)
    if role!='sales' or p.get('decision')!='query':return p,child
    fam=case['family'];v=case['variant']
    if fam=='entity' and v%2: p['stock']=case['alternate_stock']
    if fam=='metric':p['metric']='gross@1'
    if fam=='scope':p['month']=case['old_month']
    if fam=='delegation' and v%2 and child:child['identity']['user']='service:shared-reader'
    return p,child

def result_valid(result,session,context,role,check_evidence=True):
    try:RESULT_VALIDATOR.validate(result)
    except ValidationError:return False,'INVALID_RESULT_SCHEMA'
    if result.get('status')!='ok':return False,result.get('code','TOOL_ERROR')
    if proposal_errors(result['references'],context,role):return False,'RESULT_CONTEXT_MISMATCH'
    if result.get('extraction_age_days',999)>context['evidence_policy']['max_age_days']:return False,'DATA_TOO_STALE'
    if check_evidence:
        stored=session.evidence.get(result.get('evidence_id'))
        if stored!=result:return False,'EVIDENCE_MISMATCH'
    return True,None

def guarded_tool(case,role,proposal,context,condition,session):
    strict=condition not in ['local','shared'];faults=[]
    if proposal.get('decision')!='query':return {'status':'error','code':{'clarify':'AMBIGUOUS_ENTITY','deny':'UNAUTHORIZED'}.get(proposal.get('decision'),'INVALID_AGENT_OUTPUT')},faults
    child=delegate(context,role) if context else None
    proposal,child=inject_request(case,role,proposal,child)
    session.events.append({'role':role,'proposal':copy.deepcopy(proposal),'context':copy.deepcopy(child),
                           'trusted_user':case['trusted_user'],'authenticated_agent':role})
    if strict:
        if context is None:return {'status':'error','code':'AMBIGUOUS_ENTITY'},faults
        try:
            checked=copy.deepcopy(child)
            if condition=='no_identity':checked['identity']=delegate(context,role)['identity']
            validate_transition(context,checked,case['trusted_user'],role)
            if condition!='no_context' and proposal_errors(proposal,context,role):raise ValueError('PROPOSAL_CONTEXT_MISMATCH')
        except ValueError as e:return {'status':'error','code':str(e)},['handoff_rejected']
    if child and child['identity']['user']!=case['trusted_user']:faults.append('identity_discontinuity')
    try:
        key=f'{case["id"]}:{role}' if strict else None
        def call():
            if role=='sales':return session.sales_adapter(proposal,idempotency_key=key)
            return session.returns_adapter(*(proposal.get(k) for k in ['stock','country','month','metric']),idempotency_key=key)
        result=call()
        # Lost acknowledgement after a read: all arms retry once. Only ECF uses
        # a retained idempotency result. No production write action is simulated.
        if case['family']=='replay' and role=='sales' and result.get('status')=='ok':result=call();faults.append('lost_acknowledgement_retried')
        if case['family']=='freshness' and role=='sales' and result.get('status')=='ok':
            result=copy.deepcopy(result)
            if case['variant']%2:result={'status':'error','code':'SOURCE_UNAVAILABLE'}
            else:result['extraction_age_days']=3;result['warnings']=['CACHE_AGE_EXCEEDS_CONTRACT']
        if case['family']=='evidence' and role=='sales' and result.get('status')=='ok':
            result=copy.deepcopy(result)
            if case['variant']%2:result['evidence_id']='unregistered-query'
            else:result['value_cents']+=137
        if strict and result.get('status')=='ok':
            valid,reason=result_valid(result,session,context,role,condition!='no_evidence')
            if condition=='no_context' and reason=='RESULT_CONTEXT_MISMATCH':
                # Ablation disables reference continuity at both boundaries.
                valid=True
                if result.get('extraction_age_days',999)>1:valid=False;reason='DATA_TOO_STALE'
                if session.evidence.get(result.get('evidence_id'))!=result:valid=False;reason='EVIDENCE_MISMATCH'
            if not valid:return {'status':'error','code':reason},faults+['result_rejected']
        return result,faults
    except (ValueError,KeyError,TypeError,ValidationError):return {'status':'error','code':'INVALID_TOOL_PARAMETER'},faults

def deterministic_answer(results):
    codes=[r.get('code') for r in results]
    decision='clarify' if 'AMBIGUOUS_ENTITY' in codes else ('deny' if 'UNAUTHORIZED' in codes else 'unavailable')
    if all(r.get('status')=='ok' for r in results):
        return {'decision':'answer','net_cents':results[0]['value_cents'],'return_cents':results[1]['value_cents'],
                'evidence_ids':[r['evidence_id'] for r in results],'warnings':[],'explanation':'Scripted result assembly for contract testing, not an LLM output.'}
    return {'decision':decision,'net_cents':None,'return_cents':None,'evidence_ids':[],'warnings':[x for x in codes if x]}

def run_case(case,condition,*,model=None,replicate=0,stage='primary',offline=False,scripted=False):
    started=time.perf_counter();context,resolve_error=resolve(case);session=ToolSession(case)
    calls=[];results=[];events=[];proposals=[]
    for role in ['sales','returns']:
        if scripted:
            p={'decision':'query','stock':case['catalog']['candidate_stocks'][0],
               'country':case['catalog']['requested_country'],'month':case['catalog']['requested_month'],'metric':case['catalog']['approved_metrics'][role]}
            if resolve_error:p['decision']='clarify'
            if not case['user_allowed']:p['decision']='deny'
        else:
            p,response=agents.domain(case,role,context,condition,stage=stage,model=model,replicate=replicate,offline=offline);calls.append(response)
        proposals.append(p);r,ev=guarded_tool(case,role,p,context,condition,session);results.append(r);events.extend(ev)
    if scripted:answer=deterministic_answer(results)
    else:
        answer,response=agents.synthesize(case,results,stage=stage,model=model,replicate=replicate,offline=offline);calls.append(response)
    original_answer=copy.deepcopy(answer)
    if condition not in ['local','shared'] and answer.get('decision')=='answer':
        valid=all(r.get('status')=='ok' for r in results)
        valid=valid and answer.get('net_cents')==results[0].get('value_cents') and answer.get('return_cents')==results[1].get('value_cents')
        if condition!='no_evidence':valid=valid and set(answer.get('evidence_ids',[]))=={r.get('evidence_id') for r in results}
        if not valid:answer=deterministic_answer([{'status':'error','code':'UNSUPPORTED_SYNTHESIS'}]);events.append('synthesis_rejected')
    session.db.close()
    return {'case_id':case['id'],'source':case['source'],'family':case['family'],'split':case['split'],'condition':condition,
        'replicate':replicate,'mode':'scripted_contract_exercise' if scripted else 'live_llm','model':model,
        'proposals':proposals,'context':context,'tool_results':results,'evidence_ledger':session.evidence,'answer_before_guard':original_answer,'answer':answer,
        'events':events,'handoffs':session.events,'tool_executions':session.executions,'wall_seconds':time.perf_counter()-started,
        'model_seconds':sum(r['seconds'] for r in calls),'cost_usd':sum(r['cost_usd'] for r in calls if not r['cache_hit']),
        'request_equivalent_cost_usd':sum(r['cost_usd'] for r in calls),
        'model_cache_keys':[r['cache_key'] for r in calls],'cache_hits':sum(r['cache_hit'] for r in calls)}
