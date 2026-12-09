from .contracts import ToolResult
from .db import event, identifier


def fault(db, call_id, name):
    row = db.execute('SELECT fault FROM fixture_faults WHERE call_id = %s AND tool = %s',
                     (call_id, name)).fetchone()
    return row['fault'] if row else None


def result(status='SUCCEEDED', data=None, code=None, retryable=False):
    return ToolResult(status=status, request_id=identifier('req'), data=data or {},
                      error={'code': code, 'message': code.replace('_', ' ').lower(),
                             'retryable': retryable} if code else None)


def execute(db, call_id, name, operation):
    event(db, call_id, 'tool.called', tool=name)
    outcome = operation(fault(db, call_id, name))
    # Keep raw tool data out of shared event serialization.
    audit_ref = event(db, call_id, 'tool.completed', tool=name, request_id=outcome.request_id,
                      status=outcome.status, error_code=outcome.error['code'] if outcome.error else None)
    return outcome, audit_ref
