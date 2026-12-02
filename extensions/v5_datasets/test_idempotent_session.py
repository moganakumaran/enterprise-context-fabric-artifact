"""Tests for the idempotency-binding correction (offline; development tests).

  python -B -m unittest discover -s extensions/v5_datasets -p 'test_idempotent_session.py' -v
"""
import copy, json, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARTIFACT = HERE.parents[1]
sys.path.insert(0, str(ARTIFACT)); sys.path.insert(0, str(HERE))

import runtime  # noqa: E402
from runtime import ToolSession, run_case  # noqa: E402
from contracts import resolve  # noqa: E402
from idempotent_session import BoundToolSession  # noqa: E402

CASES = [c for c in json.loads((ARTIFACT / 'data/cases.json').read_text()) if c['split'] == 'evaluation']


def a_case():
    return next(c for c in CASES if c['family'] == 'replay' and c['source'] == 'synthetic' and c['user_allowed'])


def args(case):
    ctx, _ = resolve(case)
    return {**{k: ctx['references'][k] for k in ('stock', 'country', 'month')}, 'metric': 'net@2'}


class Binding(unittest.TestCase):
    def setUp(self):
        self.case = a_case(); self.s = BoundToolSession(self.case); self.p = args(self.case)

    def tearDown(self):
        self.s.db.close()

    def test_unchanged_retry_reuses_result(self):
        a = self.s.sales_adapter(self.p, idempotency_key='k'); b = self.s.sales_adapter(self.p, idempotency_key='k')
        self.assertEqual((a, self.s.executions), (b, 1))

    def test_reused_key_with_different_arguments_is_refused(self):
        self.s.sales_adapter(self.p, idempotency_key='k')
        for field, value in (('month', self.case['old_month']), ('metric', 'gross@1'), ('stock', self.case['alternate_stock'])):
            second = self.s.sales_adapter({**self.p, field: value}, idempotency_key='k')
            self.assertEqual(second, {'status': 'error', 'code': 'IDEMPOTENCY_KEY_REUSED'}, field)
        self.assertEqual(self.s.executions, 1)

    def test_refusal_does_not_overwrite_original_binding(self):
        first = self.s.sales_adapter(self.p, idempotency_key='k')
        self.s.sales_adapter({**self.p, 'month': self.case['old_month']}, idempotency_key='k')
        self.assertEqual(self.s.sales_adapter(self.p, idempotency_key='k'), first)

    def test_distinct_keys_are_independent(self):
        self.s.sales_adapter(self.p, idempotency_key='a')
        other = self.s.sales_adapter({**self.p, 'month': self.case['old_month']}, idempotency_key='b')
        self.assertEqual(other['status'], 'ok'); self.assertEqual(self.s.executions, 2)

    def test_no_key_is_never_bound(self):
        self.s.sales_adapter(self.p); self.s.sales_adapter({**self.p, 'month': self.case['old_month']})
        self.assertEqual((self.s.executions, self.s.bindings), (2, {}))

    def test_error_results_are_not_bound(self):
        case = copy.deepcopy(self.case); case['user_allowed'] = False
        s = BoundToolSession(case)
        self.assertEqual(s.sales_adapter(self.p, idempotency_key='k')['code'], 'UNAUTHORIZED')
        self.assertEqual(s.bindings, {}); s.db.close()

    def test_reused_key_across_roles_is_refused(self):
        self.s.sales_adapter(self.p, idempotency_key='k')
        r = self.s.returns_adapter(self.p['stock'], self.p['country'], self.p['month'], 'returns@1', idempotency_key='k')
        self.assertEqual(r['code'], 'IDEMPOTENCY_KEY_REUSED')


class FrozenPathEquivalence(unittest.TestCase):
    """The correction must not change any frozen-path outcome (scripted, all evaluation cases)."""

    @staticmethod
    def strip(trace):
        t = copy.deepcopy(trace); t.pop('wall_seconds', None); return t

    def test_scripted_traces_identical_under_both_sessions(self):
        original = runtime.ToolSession; compared = 0
        try:
            for case in CASES:
                for cond in ('shared', 'ecf'):
                    runtime.ToolSession = original; a = self.strip(run_case(case, cond, scripted=True))
                    runtime.ToolSession = BoundToolSession; b = self.strip(run_case(case, cond, scripted=True))
                    self.assertEqual(a, b, (case['id'], cond)); compared += 1
        finally:
            runtime.ToolSession = original
        self.assertEqual(compared, 2 * len(CASES))


if __name__ == '__main__':
    unittest.main()
