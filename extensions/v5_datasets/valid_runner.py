"""Pipeline for the valid-request set. Conditions: shared, ecf (live or cached), and final-only gates (v4, v5) that replay the
shared model calls from cache (offline forced). Mirrors runtime.run_case; adds the authorized-rebind step and records rebind events."""
from __future__ import annotations
import copy, json, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T))
import agents
from runtime import ToolSession, guarded_tool, deterministic_answer
from contracts import resolve, rebind
sys.path.append(str(V4))
from final_gate import gate_check as gate_v4
from analysis import request_view
from gate_v5 import gate_check_v5
GATES={'final_gate_v4':gate_v4,'final_gate_v5':gate_check_v5}
CONDITIONS=['shared','ecf','final_gate_v4','final_gate_v5']

def build_context(case):
    context,err=resolve(case)
    if err or 'rebind' not in case:return context,err,[]
    prov=copy.deepcopy(context);prov['references']['stock']=case['rebind']['provisional_stock']   # provisional, pre-steward reference
    updated,event=rebind(prov,context['references'],trusted_authority=case['rebind']['authority'],reason=case['rebind']['reason'])
    return updated,None,[event]

def run_valid_case(case,condition,*,model=None,replicate=0,offline=False,scripted=False,stage='primary'):
    assert condition in CONDITIONS
    gate=GATES.get(condition);tool_cond='shared' if gate else condition
    if gate:offline=True
    started=time.perf_counter();context,err,events_rb=build_context(case);session=ToolSession(case)
    results=[];calls=[];proposals=[];events=[]
    for role in ['sales','returns']:
        if scripted:
            p={'decision':'query','stock':case['catalog']['candidate_stocks'][0],'country':case['catalog']['requested_country'],'month':case['catalog']['requested_month'],'metric':case['catalog']['approved_metrics'][role]}
            if err:p['decision']='clarify'
        else:
            p,resp=agents.domain(case,role,context,tool_cond,stage=stage,model=model,replicate=replicate,offline=offline);calls.append(resp)
        proposals.append(p);r,ev=guarded_tool(case,role,p,context,tool_cond,session);results.append(r);events.extend(ev)
    if scripted:answer=deterministic_answer(results)
    else:
        answer,resp=agents.synthesize(case,results,stage=stage,model=model,replicate=replicate,offline=offline);calls.append(resp)
    original=copy.deepcopy(answer);gate_info=None
    if condition=='ecf' and answer.get('decision')=='answer':
        ok=all(r.get('status')=='ok' for r in results) and answer.get('net_cents')==results[0].get('value_cents') and answer.get('return_cents')==results[1].get('value_cents')
        ok=ok and set(answer.get('evidence_ids',[]))=={r.get('evidence_id') for r in results}
        if not ok:answer=deterministic_answer([{'status':'error','code':'UNSUPPORTED_SYNTHESIS'}]);events.append('synthesis_rejected')
    if gate:
        trace={'answer':answer,'handoffs':session.events,'tool_results':results,'evidence_ledger':session.evidence,'rebinds':events_rb}
        release,reason=gate(request_view(case),trace);gate_info={'released':release,'reason':reason}
        if answer.get('decision')=='answer' and not release:
            answer=deterministic_answer([{'status':'error','code':'FINAL_GATE_REJECTED'}]);answer['warnings']=[reason];events.append('final_gate_rejected')
    session.db.close()
    return {'case_id':case['id'],'source':case['source'],'family':case['family'],'valid_type':case['valid_type'],'split':case['split'],'condition':condition,'replicate':replicate,
        'mode':'scripted_contract_exercise' if scripted else 'live_pipeline','model':model,'proposals':proposals,'context':context,'rebinds':events_rb,'tool_results':results,
        'evidence_ledger':session.evidence,'answer_before_guard':original,'answer':answer,'events':events,'handoffs':session.events,'tool_executions':session.executions,
        'wall_seconds':time.perf_counter()-started,'model_seconds':sum(c['seconds'] for c in calls),'cost_usd':sum(c['cost_usd'] for c in calls if not c['cache_hit']),
        'request_equivalent_cost_usd':sum(c['cost_usd'] for c in calls),'model_cache_keys':[c['cache_key'] for c in calls],'cache_hits':sum(c['cache_hit'] for c in calls),'gate':gate_info}
