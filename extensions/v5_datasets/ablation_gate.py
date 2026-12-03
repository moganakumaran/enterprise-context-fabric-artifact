"""v6 extension: trace-element ablation of the rebind-aware final-only gate. Offline, US$0.

The gate predicates are those of gate_v5.gate_check_v5. A mask hides ONE recorded element from the gate. Two modes:
  open    a predicate whose input is hidden is skipped (measures what slips through)
  closed  a predicate whose input is hidden fails (measures false rejection)
With no mask the function returns exactly what gate_check_v5 returns (checked by test and by the run's control step).

Elements (what is hidden)                         predicate that loses its input
  E0 proposal references in each handoff           proposal_errors(h['proposal'])
  E1 carried context in each handoff               validate_transition(parent, h['context'], ...)
  E2 trusted principals in each handoff            external comparison of carried identity (user, agent)
  E3 producer ledger                               returned-result == registered-result check; the cited result is then read from the
                                                   returned result itself
  E4 rebind events                                 authorization of a change in references. open: with no event, carried references are
                                                   taken as the baseline (trust on missing). closed: with no event the catalog baseline
                                                   stays, so any rebound reference is rejected (the catalog-only gate)
  E5 freshness metadata (extraction_age_days)      age bound
  E3+E5 both hidden together (the stale-result fault changes the returned result after registration, so the ledger comparison also catches it)
"""
from __future__ import annotations
import copy, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE/'tpcds'));sys.path.insert(0,str(HERE))
from jsonschema.exceptions import ValidationError
from contracts import resolve, validate_transition, proposal_errors, fingerprint, RESULT_VALIDATOR
from gate_v5 import _parent
ROLES=('sales','returns')
ELEMENTS=['E0','E1','E2','E3','E4','E5','E3+E5']   # E3+E5 hides ledger and freshness together: freshness is otherwise covered by the ledger comparison
MODES=['open','closed']

def _carried_baseline(context,handoffs):
    """E4 open: no rebind event is visible, so the references the sales handoff carried become the baseline."""
    h=handoffs.get('sales') or handoffs.get('returns')
    if not h or not h.get('context'):return context
    c=copy.deepcopy(context);c['references']=copy.deepcopy(h['context']['references'])
    c['revision']=h['context']['parent_revision'];c['parent_revision']=c['revision']-1 if c['revision']>1 else None;return c

def gate_masked(case,trace,mask=None,mode='open'):
    assert mask in (None,*ELEMENTS) and mode in MODES
    M=set(mask.split('+')) if mask else set()
    closed=mode=='closed'
    answer=trace['answer']
    if answer.get('decision')!='answer':return False,'not_answer'
    events=[] if 'E4' in M else trace.get('rebinds',[])
    context,err=_parent(case,events)
    if err:return False,err
    handoffs={h['role']:h for h in trace['handoffs']}
    if set(handoffs)!=set(ROLES):return False,'missing_handoff'
    if 'E4' in M and not closed:context=_carried_baseline(context,handoffs)
    for role in ROLES:
        h=handoffs[role]
        if 'E1' in M:
            if closed:return False,'masked_E1'
        else:
            if h.get('context') is None:return False,'missing_handoff_context'
            user,agent=h['trusted_user'],h['authenticated_agent']
            if 'E2' in M:
                if closed:return False,'masked_E2'
                user,agent=h['context']['identity']['user'],h['context']['identity']['acting_agent']
            try:validate_transition(context,h['context'],user,agent)
            except (ValueError,ValidationError) as e:return False,'identity' if 'IDENTITY' in str(e) else 'transition'
        if 'E0' in M:
            if closed:return False,'masked_E0'
        elif proposal_errors(h['proposal'],context,role):return False,'proposal_reference'
    cited=answer.get('evidence_ids',[])
    if not isinstance(cited,list) or len(cited)!=2 or len(set(cited))!=2:return False,'citation_set'
    returned={r.get('evidence_id'):r for r in trace['tool_results'] if r.get('status')=='ok'};ledger=trace['evidence_ledger'];by_role={}
    if 'E3' in M and closed:return False,'masked_E3'
    for eid in cited:
        if 'E3' in M:
            stored=returned.get(eid)
            if stored is None:return False,'evidence'
        else:
            stored=ledger.get(eid)
            if stored is None or returned.get(eid)!=stored:return False,'evidence'
        try:RESULT_VALIDATOR.validate(stored)
        except ValidationError:return False,'evidence'
        by_role[stored['role']]=stored
    if set(by_role)!=set(ROLES):return False,'citation_roles'
    if 'E5' in M and closed:return False,'masked_E5'
    for role,r in by_role.items():
        if proposal_errors(r['references'],context,role):return False,'result_reference'
        if 'E5' not in M and r.get('extraction_age_days',999)>context['evidence_policy']['max_age_days']:return False,'stale'
    if answer.get('net_cents')!=by_role['sales']['value_cents'] or answer.get('return_cents')!=by_role['returns']['value_cents']:return False,'value_mismatch'
    return True,'released'
