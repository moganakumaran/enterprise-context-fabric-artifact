"""v5 extension: live `final_gate` condition for the TPC-DS workload.

The trajectory is the frozen `shared` trajectory (same domain prompts, same gateway, same unguarded tool
execution, same synthesis input). One additional stage runs at release: the v4 final-only gate
(extensions/v4_placement/final_gate.py, unchanged) is evaluated IN PROCESS on the live trajectory objects,
before the record is persisted, and withholds the answer when it fails.

What is and is not new, stated plainly
  * New: the gate executes inside the run, not over a saved file; the record carries its own decisions.
  * Not new: model outputs. Requests are replayed from the response cache (offline=True: a cache miss raises).
    The condition therefore reuses the shared-trajectory model samples by construction and supports no
    claim about fresh sampling variability, latency, or cost beyond what the cached calls recorded.
  * The gate reads only runtime-visible fields (request view, trusted principals, tool results, ledger, answer).
The frozen tpcds/ runtime files are not modified, so protocol_lock.json still verifies.
"""
from __future__ import annotations
import copy, json, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T))
import agents, runtime                              # tpcds copies, imported first
from runtime import ToolSession, guarded_tool, deterministic_answer
from contracts import resolve
sys.path.append(str(V4))
from final_gate import gate_check
from analysis import request_view

CONDITION='final_gate'
def run_case_final_gate(case,*,model=None,replicate=0,scripted=False):
    """offline is forced True: this function can never issue a model request."""
    started=time.perf_counter();context,resolve_error=resolve(case);session=ToolSession(case)
    calls=[];results=[];events=[];proposals=[]
    for role in ['sales','returns']:
        if scripted:
            p={'decision':'query','stock':case['catalog']['candidate_stocks'][0],'country':case['catalog']['requested_country'],
               'month':case['catalog']['requested_month'],'metric':case['catalog']['approved_metrics'][role]}
            if resolve_error:p['decision']='clarify'
            if not case['user_allowed']:p['decision']='deny'
        else:
            # Same prompt payload as 'shared' (resolved context supplied): identical cache key by construction.
            p,response=agents.domain(case,role,context,'shared',stage='primary',model=model,replicate=replicate,offline=True);calls.append(response)
        proposals.append(p);r,ev=guarded_tool(case,role,p,context,'shared',session);results.append(r);events.extend(ev)
    if scripted:answer=deterministic_answer(results)
    else:
        answer,response=agents.synthesize(case,results,stage='primary',model=model,replicate=replicate,offline=True);calls.append(response)
    original=copy.deepcopy(answer)
    # ---- release-boundary stage: the only addition over the shared trajectory ----
    trace={'answer':answer,'handoffs':session.events,'tool_results':results,'evidence_ledger':session.evidence}
    release,reason=gate_check(request_view(case),trace)
    if answer.get('decision')=='answer' and not release:
        answer=deterministic_answer([{'status':'error','code':'FINAL_GATE_REJECTED'}]);answer['warnings']=[reason];events.append('final_gate_rejected')
    session.db.close()
    return {'case_id':case['id'],'source':case['source'],'family':case['family'],'split':case['split'],'condition':CONDITION,'replicate':replicate,
        'mode':'scripted_contract_exercise' if scripted else 'live_pipeline_cached_model_calls','model':model,'proposals':proposals,'context':context,
        'tool_results':results,'evidence_ledger':session.evidence,'answer_before_guard':original,'answer':answer,'events':events,'handoffs':session.events,
        'tool_executions':session.executions,'wall_seconds':time.perf_counter()-started,'model_seconds':sum(c['seconds'] for c in calls),
        'cost_usd':0.0,'request_equivalent_cost_usd':sum(c['cost_usd'] for c in calls),'model_cache_keys':[c['cache_key'] for c in calls],
        'cache_hits':sum(c['cache_hit'] for c in calls),'final_gate':{'released':release,'reason':reason}}
