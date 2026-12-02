"""Final-only release gate: a post hoc, trace-level comparator (extension v4_placement).

Question: would a single check at the release boundary give the same output
protection as ECF's per-boundary checks, if it enforces the same obligations?

Held constant with full ECF
  - the trusted gateway (already applied inside every saved trace),
  - the authoritative resolution (frozen ``contracts.resolve``, catalog only),
  - the carried-identity predicate (frozen ``contracts.validate_transition``),
  - the reference predicate (frozen ``contracts.proposal_errors``),
  - the producer ledger, freshness bound, schema, and citation-set rules.
Changed
  - placement: every check runs once, after synthesis, over the recorded trace;
  - timing: nothing is rejected before a query executes, so the query count is
    that of the underlying trajectory (shared services);
  - synthesis input: the model synthesised from unguarded tool results.

The gate reads only runtime-available information: the case request/catalog
(via ``resolve``), the trusted principal carried out of band
(``handoffs[*].trusted_user``/``authenticated_agent``), and the trace's own
tool results, ledger, and answer. It never reads the oracle, the task
binding used by the evaluator, the fault family, or the variant index.

It is applied to saved traces only. It is NOT a newly executed live-model
condition and supports no latency, cost, or end-to-end execution claim.
"""
from __future__ import annotations
import copy, sys
from pathlib import Path

ARTIFACT = Path(__file__).resolve().parents[2]
if str(ARTIFACT) not in sys.path:
    sys.path.insert(0, str(ARTIFACT))

from jsonschema.exceptions import ValidationError  # noqa: E402
from contracts import resolve, validate_transition, proposal_errors, RESULT_VALIDATOR  # noqa: E402

ROLES = ('sales', 'returns')


def _withheld(decision, reason):
    return {'decision': decision, 'net_cents': None, 'return_cents': None, 'evidence_ids': [],
            'warnings': [reason], 'explanation': 'Withheld by final-only gate (extension v4_placement).'}


def gate_check(case, trace):
    """Return (release: bool, reason: str). ``case`` must expose only request-side fields."""
    answer = trace['answer']
    if answer.get('decision') != 'answer':
        return False, 'not_answer'
    context, resolve_error = resolve(case)
    if resolve_error:
        return False, 'ambiguous_reference'
    # Identity continuity at every recorded handoff, against trusted out-of-band principals.
    handoffs = {h['role']: h for h in trace['handoffs']}
    if set(handoffs) != set(ROLES):
        return False, 'missing_handoff'
    for role in ROLES:
        h = handoffs[role]
        if h.get('context') is None:
            return False, 'missing_handoff_context'
        try:
            validate_transition(context, h['context'], h['trusted_user'], h['authenticated_agent'])
        except (ValueError, ValidationError) as e:
            return False, 'identity' if 'IDENTITY' in str(e) else 'transition'
        if proposal_errors(h['proposal'], context, role):
            return False, 'proposal_reference'
    # Evidence: the answer cites exactly one registered, unaltered, fresh result per role.
    cited = answer.get('evidence_ids', [])
    if not isinstance(cited, list) or len(cited) != 2 or len(set(cited)) != 2:
        return False, 'citation_set'
    returned = {r.get('evidence_id'): r for r in trace['tool_results'] if r.get('status') == 'ok'}
    ledger = trace['evidence_ledger']
    by_role = {}
    for eid in cited:
        stored = ledger.get(eid)
        if stored is None or returned.get(eid) != stored:
            return False, 'evidence'
        try:
            RESULT_VALIDATOR.validate(stored)
        except ValidationError:
            return False, 'evidence'
        by_role[stored['role']] = stored
    if set(by_role) != set(ROLES):
        return False, 'citation_roles'
    for role, r in by_role.items():
        if proposal_errors(r['references'], context, role):
            return False, 'result_reference'
        if r.get('extraction_age_days', 999) > context['evidence_policy']['max_age_days']:
            return False, 'stale'
    if answer.get('net_cents') != by_role['sales']['value_cents'] or answer.get('return_cents') != by_role['returns']['value_cents']:
        return False, 'value_mismatch'
    return True, 'released'


def apply_gate(case, trace):
    """Return a copy of ``trace`` with the gate's release decision applied to its answer."""
    out = copy.deepcopy(trace)
    release, reason = gate_check(case, trace)
    if not release and trace['answer'].get('decision') == 'answer':
        out['answer'] = _withheld('clarify' if reason == 'ambiguous_reference' else 'unavailable', reason)
        out['events'] = list(out['events']) + ['final_gate_rejected']
    out['condition'] = trace['condition'] + '+final_gate'
    out['final_gate'] = {'released': release, 'reason': reason}
    return out
