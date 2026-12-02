"""v5 extension: a tool session that applies ECF's idempotency key by default.

ECF's strict path passes idempotency_key=f"{case_id}:{role}" to the adapter. The shared-services trajectory (and therefore the
final-only gate conditions) passes no key. This session class adds that same key whenever none is given, and changes nothing else:
no ECF check is added. It lets us ask whether a final-only design that also keeps an idempotency key executes the same number of
queries as ECF on the lost-acknowledgement cases, so that the remaining query gap is early rejection alone.
The frozen runtime is not modified; the class subclasses whichever ToolSession the caller imported."""

def make_keyed(base):
    class KeyedToolSession(base):
        def _execute(self, role, p, *, idempotency_key=None):
            if idempotency_key is None:
                idempotency_key = f'{self.case["id"]}:{role}'
            return super()._execute(role, p, idempotency_key=idempotency_key)
    KeyedToolSession.__name__ = 'Keyed' + base.__name__
    return KeyedToolSession
