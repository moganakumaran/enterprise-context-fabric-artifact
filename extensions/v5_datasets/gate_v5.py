"""Rebind-aware final-only gate (v5). Identical to extensions/v4_placement/final_gate.py except for one thing:
the parent context against which carried handoff contexts are validated is the catalog resolution PLUS any recorded,
authorized rebind events in the trace. The v4 gate re-resolves from the catalog only, so it cannot see a legitimate rebind.
Event checks (all runtime-visible): authority == retail-steward, non-blank reason, revision chain starts at 1 and is
consecutive, and the final `after` fingerprint equals the fingerprint of the resolved references. No oracle/binding/family."""
from __future__ import annotations
import copy, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE/'tpcds'))
from jsonschema.exceptions import ValidationError
from contracts import resolve, validate_transition, proposal_errors, fingerprint, RESULT_VALIDATOR
ROLES=('sales','returns')
def _parent(case,events):
    context,err=resolve(case)
    if err:return None,'ambiguous_reference'
    if not events:return context,None
    rev=1
    for e in events:
        if e.get('authority')!='retail-steward' or not str(e.get('reason','')).strip():return None,'rebind_unauthorized'
        if e.get('context_id')!=context['context_id'] or e.get('from_revision')!=rev or e.get('to_revision')!=rev+1:return None,'rebind_chain'
        rev+=1
    if events[-1].get('after')!=fingerprint(context['references']):return None,'rebind_references'
    context=copy.deepcopy(context);context['revision']=rev;context['parent_revision']=rev-1
    return context,None
def gate_check_v5(case,trace):
    answer=trace['answer']
    if answer.get('decision')!='answer':return False,'not_answer'
    context,err=_parent(case,trace.get('rebinds',[]))
    if err:return False,err
    handoffs={h['role']:h for h in trace['handoffs']}
    if set(handoffs)!=set(ROLES):return False,'missing_handoff'
    for role in ROLES:
        h=handoffs[role]
        if h.get('context') is None:return False,'missing_handoff_context'
        try:validate_transition(context,h['context'],h['trusted_user'],h['authenticated_agent'])
        except (ValueError,ValidationError) as e:return False,'identity' if 'IDENTITY' in str(e) else 'transition'
        if proposal_errors(h['proposal'],context,role):return False,'proposal_reference'
    cited=answer.get('evidence_ids',[])
    if not isinstance(cited,list) or len(cited)!=2 or len(set(cited))!=2:return False,'citation_set'
    returned={r.get('evidence_id'):r for r in trace['tool_results'] if r.get('status')=='ok'};ledger=trace['evidence_ledger'];by_role={}
    for eid in cited:
        stored=ledger.get(eid)
        if stored is None or returned.get(eid)!=stored:return False,'evidence'
        try:RESULT_VALIDATOR.validate(stored)
        except ValidationError:return False,'evidence'
        by_role[stored['role']]=stored
    if set(by_role)!=set(ROLES):return False,'citation_roles'
    for role,r in by_role.items():
        if proposal_errors(r['references'],context,role):return False,'result_reference'
        if r.get('extraction_age_days',999)>context['evidence_policy']['max_age_days']:return False,'stale'
    if answer.get('net_cents')!=by_role['sales']['value_cents'] or answer.get('return_cents')!=by_role['returns']['value_cents']:return False,'value_mismatch'
    return True,'released'
