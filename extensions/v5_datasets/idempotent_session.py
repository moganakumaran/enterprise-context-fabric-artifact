"""Versioned correction for the idempotency-binding defect (v4 finding M7).

The frozen ``ToolSession.memo`` is keyed only by the idempotency key, so a
different request under a reused key silently receives the earlier result.
``BoundToolSession`` binds each key to a fingerprint of (role, arguments) and
refuses a reused key with different arguments (``IDEMPOTENCY_KEY_REUSED``),
the policy documented for idempotency keys in common payment-API practice.

This is a post-freeze extension: the frozen runtime is not modified, and the
frozen results are unaffected because the defect is unreachable on their path
(see test_idempotent_session.py::FrozenPathEquivalence).
"""
import sys
from pathlib import Path

ARTIFACT = Path(__file__).resolve().parents[2]
if str(ARTIFACT) not in sys.path:
    sys.path.insert(0, str(ARTIFACT))

from runtime import ToolSession  # noqa: E402
from contracts import fingerprint  # noqa: E402

ARG_KEYS = ('stock', 'country', 'month', 'metric')
REUSED = {'status': 'error', 'code': 'IDEMPOTENCY_KEY_REUSED'}


class BoundToolSession(ToolSession):
    def __init__(self, case):
        super().__init__(case)
        self.bindings = {}

    def _execute(self, role, p, *, idempotency_key=None):
        fp = None
        if idempotency_key is not None:
            fp = fingerprint({'role': role, **{k: p.get(k) for k in ARG_KEYS}})
            bound = self.bindings.get(idempotency_key)
            if bound is not None and bound != fp:
                return dict(REUSED)
        result = super()._execute(role, p, idempotency_key=idempotency_key)
        # Bind only keys the parent actually memoized (successful executions).
        if idempotency_key is not None and idempotency_key in self.memo:
            self.bindings.setdefault(idempotency_key, fp)
        return result
