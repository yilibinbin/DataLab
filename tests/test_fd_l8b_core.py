"""Nested session scopes must retain cooperative cancellation."""
import pytest

from datalab_core.jobs import ComputeJobRequest, JobMode
from datalab_core.results import ResultEnvelope, ResultKind, ResultStatus
from datalab_core.session import SessionService
from shared.cancellation import (
    _CURRENT_CANCELLATION_TOKEN, check_cancelled, external_cancellation_scope,
)


@pytest.mark.parametrize('outer,own', [(True, False), (False, True), (False, False), (None, None)])
def test_session_composes_checkers_and_restores_outer_token(outer, own):
    called = []

    def handler(request):
        check_cancelled()
        called.append(request.request_id)
        return ResultEnvelope(kind=ResultKind.TEXT, status=ResultStatus.SUCCEEDED, payload={'text': 'ok'})

    service = SessionService(handlers={JobMode.STATISTICS: handler},
                             cancellation_checker=None if own is None else lambda: own)
    with external_cancellation_scope(None if outer is None else lambda: outer):
        previous = _CURRENT_CANCELLATION_TOKEN.get()
        result = service.submit(ComputeJobRequest(mode=JobMode.STATISTICS, inputs={}, request_id='nested'))
        assert _CURRENT_CANCELLATION_TOKEN.get() is previous
    assert result.status is (ResultStatus.CANCELLED if outer or own else ResultStatus.SUCCEEDED)
    assert called == ([] if outer or own else ['nested'])
    assert service.active_request_id is None


def test_outer_cancellation_changes_during_handler():
    cancelled = False
    reached = []

    def handler(request):
        nonlocal cancelled
        cancelled = True
        check_cancelled()
        reached.append('after checkpoint')
        return ResultEnvelope(kind=ResultKind.TEXT, status=ResultStatus.SUCCEEDED, payload={'text': 'ok'})

    with external_cancellation_scope(lambda: cancelled):
        result = SessionService(handlers={JobMode.STATISTICS: handler}).submit(
            ComputeJobRequest(mode=JobMode.STATISTICS, inputs={}))
    assert result.status is ResultStatus.CANCELLED
    assert reached == []
