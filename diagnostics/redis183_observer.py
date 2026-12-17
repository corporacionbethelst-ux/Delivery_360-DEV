"""Observe fail-closed decisions only, without wrapping or delaying Redis I/O."""
import json
import sys
import traceback
from pathlib import Path
import pytest
STATE = {}
def pytest_runtest_setup(item):
    if item.originalname != 'test_async_token_real_redis_integer_reference_large_policy':
        return
    from app.core.async_rate_budget import AsyncRedisSlidingBudget
    original = AsyncRedisSlidingBudget.denied
    STATE.clear()
    STATE.update(records=[])
    def denied(limit):
        error = sys.exception()
        frame = sys._getframe(1)
        row = dict(limit=limit, error_type=type(error).__name__ if error else None,
                   traceback=traceback.format_exception(error) if error else [],
                   raw_reply=frame.f_locals.get('values'))
        STATE['records'].append(row)
        return original(limit)
    AsyncRedisSlidingBudget.denied = staticmethod(denied)
    STATE['restore'] = (AsyncRedisSlidingBudget, original)
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != 'call' or item.originalname != 'test_async_token_real_redis_integer_reference_large_policy':
        return
    cls, original = STATE.pop('restore')
    cls.denied = staticmethod(original)
    data = dict(nodeid=item.nodeid, outcome=report.outcome, records=STATE['records'])
    folder = Path('/tmp/redis183-diagnostic')
    folder.mkdir(exist_ok=True)
    name = item.nodeid.rsplit('[', 1)[-1].rstrip(']')
    (folder / (name + '.json')).write_text(json.dumps(data, indent=2))
    report.sections.append(('Synthetic Redis fail-closed diagnostic', json.dumps(data)))
    print('REDIS183_DIAGNOSTIC ' + json.dumps(data), flush=True)
