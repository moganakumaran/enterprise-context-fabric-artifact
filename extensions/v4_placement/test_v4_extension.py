"""Extension v4_placement tests (offline; scripted drivers; no model calls).

These are DEVELOPMENT tests written during the v4 revision. They were not
frozen before the frozen experiment and are not held-out evaluation evidence.
A test whose name starts with ``test_FINDING_`` records a defect found by this
extension; it asserts the *policy* and is marked expectedFailure so the suite
documents the defect instead of hiding it. Historical runtime code is not
modified.

  python -B -m unittest discover -s extensions/v4_placement -p 'test_v4_extension.py' -v
"""
import ast, copy, json, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARTIFACT = HERE.parents[1]
sys.path.insert(0, str(ARTIFACT)); sys.path.insert(0, str(HERE))

from contracts import resolve, delegate, validate_transition, proposal_errors, rebind  # noqa: E402
from runtime import ToolSession, run_case, result_valid  # noqa: E402
from final_gate import gate_check, apply_gate  # noqa: E402
from analysis import request_view  # noqa: E402

CASES = [c for c in json.loads((ARTIFACT / 'data/cases.json').read_text()) if c['split'] == 'evaluation']


def case_of(family, variant, source='synthetic'):
    return next(c for c in CASES if c['family'] == family and c['variant'] == variant and c['source'] == source)


def scripted(case, condition='shared'):
    return run_case(case, condition, scripted=True)


class FinalGate(unittest.TestCase):
    """The comparator enforces the stated obligations, on valid and faulted traces."""

    def check(self, family, variant, expected_release, expected_reason=None):
        case = case_of(family, variant)
        trace = scripted(case)
        release, reason = gate_check(request_view(case), trace)
        self.assertEqual(release, expected_release, (family, variant, reason))
        if expected_reason:
            self.assertEqual(reason, expected_reason)

    def test_valid_clean_trace_released(self):
        for v in range(4):
            self.check('clean', v, True, 'released')

    def test_valid_replay_trace_released(self):
        self.check('replay', 0, True, 'released')

    def test_ambiguous_reference_withheld(self):
        # The scripted driver never answers an ambiguous task, so use the saved live
        # shared-services traces in which the model did release an answer.
        released = [json.loads(p.read_text()) for p in sorted((ARTIFACT / 'results/main').glob('*_shared_*.json'))]
        released = [t for t in released if t['family'] == 'entity' and t['answer'].get('decision') == 'answer'
                    and len(next(c for c in CASES if c['id'] == t['case_id'])['catalog']['candidate_stocks']) > 1]
        self.assertEqual(len(released), 20)
        for t in released:
            case = next(c for c in CASES if c['id'] == t['case_id'])
            self.assertEqual(gate_check(request_view(case), t), (False, 'ambiguous_reference'))

    def test_changed_product_withheld(self):
        self.check('entity', 1, False, 'proposal_reference')

    def test_metric_drift_withheld(self):
        self.check('metric', 0, False, 'proposal_reference')

    def test_scope_drift_withheld(self):
        self.check('scope', 0, False, 'proposal_reference')

    def test_substituted_identity_withheld(self):
        self.check('delegation', 1, False, 'identity')

    def test_stale_result_withheld(self):
        # The frozen freshness fault rewrites the result after ledger registration,
        # so ledger equality fails before the age bound is consulted. The release
        # decision is the same; only the diagnostic label differs.
        self.check('freshness', 0, False, 'evidence')

    def test_stale_but_registered_result_withheld(self):
        case = case_of('clean', 0)
        trace = scripted(case)
        for rec in list(trace['tool_results']) + list(trace['evidence_ledger'].values()):
            rec['extraction_age_days'] = 3
        self.assertEqual(gate_check(request_view(case), trace), (False, 'stale'))

    def test_altered_value_withheld(self):
        self.check('evidence', 0, False, 'evidence')

    def test_unregistered_evidence_withheld(self):
        self.check('evidence', 1, False, 'evidence')

    def test_scripted_traces_match_ecf_release_decisions(self):
        """On every scripted evaluation trace the gate and full ECF agree on release."""
        for case in CASES:
            gated = apply_gate(request_view(case), scripted(case, 'shared'))
            ecf = scripted(case, 'ecf')
            self.assertEqual(gated['answer']['decision'] == 'answer', ecf['answer']['decision'] == 'answer', case['id'])

    def test_gate_sees_no_evaluator_or_fault_fields(self):
        """Request view hides binding/family/variant; the gate must still work."""
        view = request_view(case_of('clean', 0))
        for hidden in ('binding', 'family', 'variant', 'alternate_stock', 'old_month'):
            self.assertNotIn(hidden, view)
        tree = ast.parse((HERE / 'final_gate.py').read_text())
        imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse(imported & {'evaluate', 'oracle', 'analysis'}, imported)
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | \
                {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 20}
        self.assertFalse(names & {'binding', 'family', 'variant', 'oracle'}, names & {'binding', 'family', 'variant', 'oracle'})

    def test_answer_value_must_match_ledger(self):
        case = case_of('clean', 0)
        trace = scripted(case)
        trace['answer']['net_cents'] += 1
        self.assertEqual(gate_check(request_view(case), trace), (False, 'value_mismatch'))


class ValidVersusFaulted(unittest.TestCase):
    """Qualitatively different legitimate/illegitimate pairs at the frozen interfaces."""

    def setUp(self):
        self.case = case_of('clean', 0)
        self.context, _ = resolve(self.case)

    # 1. Authorized rebind versus silent reference drift
    def test_authorized_rebind_then_delegation_accepted(self):
        refs = copy.deepcopy(self.context['references']); refs['month'] = '2026-08'
        rebound, event = rebind(self.context, refs, trusted_authority='retail-steward', reason='steward correction')
        child = delegate(rebound, 'sales')
        validate_transition(rebound, child, self.case['trusted_user'], 'sales')
        proposal = {'stock': refs['stock'], 'country': refs['country'], 'month': '2026-08', 'metric': 'net@2'}
        self.assertEqual(proposal_errors(proposal, rebound, 'sales'), [])
        self.assertEqual((event['from_revision'], event['to_revision'], event['authority']), (1, 2, 'retail-steward'))

    def test_silent_reference_drift_rejected(self):
        child = delegate(self.context, 'sales'); child['references']['month'] = '2026-08'
        with self.assertRaisesRegex(ValueError, 'UNRECORDED_REFERENCE_CHANGE'):
            validate_transition(self.context, child, self.case['trusted_user'], 'sales')

    def test_pre_rebind_reference_rejected_after_rebind(self):
        refs = copy.deepcopy(self.context['references']); refs['month'] = '2026-08'
        rebound, _ = rebind(self.context, refs, trusted_authority='retail-steward', reason='steward correction')
        old = {'stock': refs['stock'], 'country': refs['country'], 'month': self.context['references']['month'], 'metric': 'net@2'}
        self.assertEqual(proposal_errors(old, rebound, 'sales'), ['month'])

    # 2. Valid delegation chain versus substituted or truncated chain
    def test_valid_chain_accepted(self):
        validate_transition(self.context, delegate(self.context, 'returns'), self.case['trusted_user'], 'returns')

    def test_truncated_chain_rejected(self):
        child = delegate(self.context, 'sales'); child['identity']['delegation_chain'] = ['sales']
        with self.assertRaisesRegex(ValueError, 'IDENTITY_DISCONTINUITY'):
            validate_transition(self.context, child, self.case['trusted_user'], 'sales')

    def test_substituted_acting_agent_rejected(self):
        child = delegate(self.context, 'sales'); child['identity']['acting_agent'] = 'returns'
        with self.assertRaisesRegex(ValueError, 'IDENTITY_DISCONTINUITY'):
            validate_transition(self.context, child, self.case['trusted_user'], 'sales')

    def test_gate_rejects_truncated_chain_in_trace(self):
        trace = scripted(self.case)
        trace['handoffs'][1]['context']['identity']['delegation_chain'] = ['returns']
        self.assertEqual(gate_check(request_view(self.case), trace), (False, 'identity'))

    # 3. Role-specific approved metrics versus substitution of the assigned metric
    def test_role_specific_metrics_accepted(self):
        for role, metric in (('sales', 'net@2'), ('returns', 'returns@1')):
            p = {**{k: self.context['references'][k] for k in ('stock', 'country', 'month')}, 'metric': metric}
            self.assertEqual(proposal_errors(p, self.context, role), [])

    def test_capability_allowed_but_unassigned_metric_rejected_by_binding(self):
        session = ToolSession(self.case)
        p = {**{k: self.context['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'gross@1'}
        self.assertEqual(session.sales_adapter(p)['status'], 'ok')          # gateway capability allows it
        self.assertEqual(proposal_errors(p, self.context, 'sales'), ['metric'])  # task binding does not
        session.db.close()

    def test_returns_metric_outside_sales_capability(self):
        session = ToolSession(self.case)
        p = {**{k: self.context['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'returns@1'}
        self.assertEqual(session.sales_adapter(p)['code'], 'UNAUTHORIZED_CAPABILITY')
        session.db.close()

    # 4. Evidence from another task, including an equal numerical value
    def test_evidence_from_other_task_rejected_even_with_equal_value(self):
        other = case_of('clean', 1)
        mine, theirs = ToolSession(self.case), ToolSession(other)
        p = {**{k: self.context['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'net@2'}
        own = mine.sales_adapter(p)
        octx, _ = resolve(other)
        foreign = theirs.sales_adapter({**{k: octx['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'net@2'})
        forged = copy.deepcopy(foreign); forged['value_cents'] = own['value_cents']
        ok, reason = result_valid(forged, mine, self.context, 'sales')
        self.assertFalse(ok); self.assertEqual(reason, 'RESULT_CONTEXT_MISMATCH')
        relabeled = copy.deepcopy(own); relabeled['evidence_id'] = foreign['evidence_id']
        ok, reason = result_valid(relabeled, mine, self.context, 'sales')
        self.assertFalse(ok); self.assertEqual(reason, 'EVIDENCE_MISMATCH')
        mine.db.close(); theirs.db.close()

    def test_gate_rejects_cross_role_citation(self):
        trace = scripted(self.case)
        sales_id = trace['answer']['evidence_ids'][0]
        trace['answer']['evidence_ids'] = [sales_id, sales_id]
        self.assertEqual(gate_check(request_view(self.case), trace), (False, 'citation_set'))

    # 5. Unchanged retry versus idempotency-key reuse with different arguments
    def test_unchanged_retry_reuses_result(self):
        session = ToolSession(self.case)
        p = {**{k: self.context['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'net@2'}
        first = session.sales_adapter(p, idempotency_key='k'); second = session.sales_adapter(p, idempotency_key='k')
        self.assertEqual((first, session.executions), (second, 1))
        session.db.close()

    @unittest.expectedFailure
    def test_FINDING_idempotency_key_not_bound_to_arguments(self):
        """Policy: a reused key with different arguments must not return the old result.

        FINDING: ToolSession.memo is keyed only by the idempotency key, so a
        different request under the same key returns the earlier result. In the
        frozen ECF path this is not reachable (the key is case:role and the
        proposal check precedes execution, so a retried request has identical
        arguments), but the adapter itself does not enforce the binding.
        """
        session = ToolSession(self.case)
        p = {**{k: self.context['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'net@2'}
        session.sales_adapter(p, idempotency_key='k')
        changed = {**p, 'month': self.case['old_month']}
        second = session.sales_adapter(changed, idempotency_key='k')
        session.db.close()
        self.assertNotEqual(second.get('references', {}).get('month'), p['month'])

    # 6. Coherent but wrong proposal/result pair still fails the task binding
    def test_coherent_wrong_month_pair_rejected(self):
        case = case_of('scope', 0)
        trace = scripted(case, 'shared')
        sales = next(r for r in trace['tool_results'] if r.get('role') == 'sales')
        self.assertEqual(sales['references']['month'], case['old_month'])  # proposal and result agree with each other
        self.assertFalse(gate_check(request_view(case), trace)[0])
        self.assertNotEqual(scripted(case, 'ecf')['answer']['decision'], 'answer')


if __name__ == '__main__':
    unittest.main()
