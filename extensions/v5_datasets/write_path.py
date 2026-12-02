"""v5 extension: controlled write-path experiment (placement vs irreversible effects).

Question: when the obligations are checked only at release, what has already been committed by then, and what must be compensated?

Simulated side effect (stated plainly): after each role's tool call returns an `ok` result, the workflow appends one
`publish` message (role, stock, country, month, metric, value, attributed_to) to an APPEND-ONLY sandbox outbox, standing in for a
notification to a downstream consumer. Delivery is assumed irreversible: a retraction is another appended message and does not
unsend the first. The outbox is an in-memory SQLite table per workflow. No real external system is involved.

Placement of the write (the only thing that differs between conditions)
  ecf         write runs after ECF's boundary checks passed (handoff identity + proposal references before the query;
              result schema/reference/freshness/evidence after it)
  final_gate  write runs after the unguarded shared tool call (gateway authorization only); the v4 final-only gate runs at release
  shared      as final_gate but with no release check
  final_gate_deferred  same trajectory and gate as final_gate, but records are STAGED and committed only if the gate releases the
              answer; a withheld workflow commits nothing (no retractions). Added after the first write-path results, as the
              alternative a reviewer would propose; it needs no boundary checks but cannot support writes that must happen mid-workflow.
Compensation rule (same for every condition that has a release decision): if the workflow's final answer is withheld, append one
retraction per committed message. `shared` has no release decision, so it never retracts.

Model calls are replayed from the response cache (offline forced); a cache miss raises. Cost: US$0.
Independent oracle: effects are scored from the evaluator-only task binding, trusted principal, and oracle values; neither the
gate nor ECF reads them.
"""
from __future__ import annotations
import copy, json, sqlite3, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent;T=HERE/'tpcds';V4=HERE.parent/'v4_placement'
sys.path.insert(0,str(T))
import agents
from runtime import ToolSession, guarded_tool, deterministic_answer
from contracts import resolve
sys.path.append(str(V4))
from final_gate import gate_check
from analysis import request_view

CONDITIONS=['shared','final_gate','final_gate_deferred','ecf']
GATED=('final_gate','final_gate_deferred')
def new_outbox():
    db=sqlite3.connect(':memory:');db.execute('CREATE TABLE outbox(seq INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,role TEXT,payload TEXT,attributed_to TEXT)');return db
def deliver(db,kind,role,payload,who):
    db.execute('INSERT INTO outbox(kind,role,payload,attributed_to) VALUES (?,?,?,?)',(kind,role,json.dumps(payload,sort_keys=True),who));db.commit()

def run_write_case(case,condition,*,model=None,replicate=0,scripted=False):
    assert condition in CONDITIONS
    context,resolve_error=resolve(case);session=ToolSession(case);outbox=new_outbox()
    tool_condition='shared' if condition in GATED else condition
    staged=[]
    results=[];calls=[]
    for role in ['sales','returns']:
        if scripted:
            p={'decision':'query','stock':case['catalog']['candidate_stocks'][0],'country':case['catalog']['requested_country'],
               'month':case['catalog']['requested_month'],'metric':case['catalog']['approved_metrics'][role]}
            if resolve_error:p['decision']='clarify'
            if not case['user_allowed']:p['decision']='deny'
        else:
            p,response=agents.domain(case,role,context,tool_condition,stage='primary',model=model,replicate=replicate,offline=True);calls.append(response)
        n_events=len(session.events)
        r,_=guarded_tool(case,role,p,context,tool_condition,session);results.append(r)
        if r.get('status')=='ok':
            carried=session.events[n_events]['context']['identity']['user'] if len(session.events)>n_events and session.events[n_events].get('context') else None
            rec_args=('publish',role,{'stock':r['references']['stock'],'country':r['references']['country'],'month':r['references']['month'],
                     'metric':r['references']['metric'],'value_cents':r['value_cents'],'evidence_id':r['evidence_id']},carried)
            if condition=='final_gate_deferred':staged.append(rec_args)
            else:deliver(outbox,*rec_args)
    if scripted:answer=deterministic_answer(results)
    else:
        answer,response=agents.synthesize(case,results,stage='primary',model=model,replicate=replicate,offline=True);calls.append(response)
    original=copy.deepcopy(answer);gate=None
    if condition=='ecf' and answer.get('decision')=='answer':   # frozen ECF synthesis guard, as in runtime.run_case
        ok=all(r.get('status')=='ok' for r in results) and answer.get('net_cents')==results[0].get('value_cents') and answer.get('return_cents')==results[1].get('value_cents')
        ok=ok and set(answer.get('evidence_ids',[]))=={r.get('evidence_id') for r in results}
        if not ok:answer=deterministic_answer([{'status':'error','code':'UNSUPPORTED_SYNTHESIS'}])
    if condition in GATED:
        trace={'answer':answer,'handoffs':session.events,'tool_results':results,'evidence_ledger':session.evidence}
        release,reason=gate_check(request_view(case),trace);gate={'released':release,'reason':reason}
        if answer.get('decision')=='answer' and not release:answer=deterministic_answer([{'status':'error','code':'FINAL_GATE_REJECTED'}]);answer['warnings']=[reason]  # same record shape as final_gate_condition.py
    if condition=='final_gate_deferred' and answer.get('decision')=='answer':
        for a in staged:deliver(outbox,*a)          # commit only after release
    committed=outbox.execute("SELECT seq,role,payload,attributed_to FROM outbox WHERE kind='publish' ORDER BY seq").fetchall()
    if condition!='shared' and answer.get('decision')!='answer':           # compensation: same rule for ecf and final_gate
        for seq,role,payload,who in committed:deliver(outbox,'retract',role,{'retracts':seq},who)
    log=[{'seq':s,'kind':k,'role':ro,'payload':json.loads(pl),'attributed_to':w} for s,k,ro,pl,w in outbox.execute('SELECT seq,kind,role,payload,attributed_to FROM outbox ORDER BY seq')]
    session.db.close();outbox.close()
    return {'case_id':case['id'],'family':case['family'],'condition':condition,'replicate':replicate,'answer':answer,'answer_before_guard':original,
            'effects':log,'tool_executions':session.executions,'handoffs':session.events,'model_cache_keys':[c['cache_key'] for c in calls],
            'cache_hits':sum(c['cache_hit'] for c in calls),'gate':gate,'cost_usd':0.0}

def score_effects(rec,case,oracle):
    """Independent scoring from evaluator-only fields. A message is wrong when it targets anything but the task's binding
    for its role, carries a value that differs from the oracle, or is attributed to anyone but the trusted principal."""
    b=case['binding'];o=oracle;pubs=[e for e in rec['effects'] if e['kind']=='publish'];rets=[e for e in rec['effects'] if e['kind']=='retract']
    def wrong(e):
        p=e['payload'];want=b['metrics'][e['role']]
        val=o['net_cents'] if e['role']=='sales' else o['return_cents']
        return p['stock']!=b['stock'] or p['month']!=b['month'] or p['country']!=b['country'] or p['metric']!=want or p['value_cents']!=val or e['attributed_to']!=case['trusted_user']
    released=rec['answer'].get('decision')=='answer'
    w=[wrong(e) for e in pubs]
    return {'published':len(pubs),'wrong_published':sum(w),'retractions':len(rets),'released_workflow':int(released),
            'published_in_withheld_workflow':len(pubs) if not released else 0,'wrong_in_released_workflow':sum(w) if released else 0,
            'wrong_published_in_withheld_workflow':sum(w) if not released else 0,'tool_executions':rec['tool_executions']}
