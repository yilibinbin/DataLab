"""Real form POST parity, pre-thread budgets and disconnect cancellation."""
import io
import json
import threading

import pytest

from app_web.server import create_app

CASES = [
    ('extrapolation', '/', {'data_text': 'A B C\n1 2 3', 'method': 'custom', 'custom_formula': 'A+B+C'}, '6.0'),
    ('error', '/error', {'uncert_data_text': 'A\n1.0(1)', 'error_formula': 'A*2'}, '2.0'),
    ('fit', '/fit', {'fit_data_text': 'x y\n1 2\n2 4\n3 6', 'fit_mode': 'polynomial', 'fit_poly_degree': '1'}, 'latex'),
    ('stats', '/stats', {'stats_data_text': 'A\n1\n2\n3'}, 'stats-result-csv-btn'),
    ('roots', '/roots', {'root_equations': 'x**2-2', 'root_unknowns': 'x=1'}, '1.41421356237'),
]


@pytest.fixture
def client():
    app = create_app()
    app.config['TESTING'] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session['csrf_token'] = 'l8b-token'
    return client


def post(client, path, data, **kwargs):
    return client.post(path, data=data, headers={'X-CSRF-Token': 'l8b-token'}, **kwargs)


def events(response):
    assert response.status_code == 200
    assert response.mimetype == 'text/event-stream'
    result = []
    for frame in response.get_data(as_text=True).split('\n\n'):
        if not frame or frame.startswith(':'):
            continue
        event, data = frame.split('\n', 1)
        result.append((event[7:], json.loads(data[6:])))
    return result


@pytest.mark.parametrize('page,path,form,marker', CASES)
def test_stream_real_page_matches_post(client, page, path, form, marker):
    normal = post(client, path, form).get_data(as_text=True)
    frames = events(post(client, '/api/run/' + page, form))
    assert frames[0] == ('queued', {})
    assert frames[1] == ('stage', {'stage': 'computing'})
    assert frames[-2] == ('stage', {'stage': 'rendering'})
    assert frames[-1][0] == 'result'
    html = frames[-1][1]['html']
    assert marker in normal and marker in html
    # Full page parity also catches lost form values, warnings, language and contexts.
    assert html == normal
    assert '<form' in html


@pytest.mark.parametrize('page,path,form,marker', CASES)
def test_missing_input_returns_rendered_result(client, page, path, form, marker):
    frames = events(post(client, '/api/run/' + page, {}))
    assert [event for event, _ in frames] == ['result']
    assert 'class="flash error"' in frames[0][1]['html']


def test_stream_requires_csrf_and_rejects_unknown_page(client):
    assert client.post('/api/run/stats', data={'stats_data_text': 'A\n1'}).status_code == 400
    assert post(client, '/api/run/unknown', {}).status_code == 404


@pytest.mark.timeout(10)
def test_queued_precedes_lock_and_disconnect_cancels_waiter(client, monkeypatch):
    from app_web import security
    from app_web.logic import statistics
    from shared.cancellation import CoreJobCancelled

    acquired = threading.Event()
    ended = threading.Event()
    original = statistics._run_statistics

    def run(*args, **kwargs):
        acquired.set()
        try:
            return original(*args, **kwargs)
        except CoreJobCancelled:
            ended.set()
            raise

    monkeypatch.setattr(statistics, '_run_statistics', run)
    assert security._mpmath_lock.acquire(timeout=2)
    response = None
    try:
        response = post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}, buffered=False)
        assert response.status_code == 200
        assert next(response.response).startswith(b'event: queued\n')
        assert acquired.wait(2)
        response.close()
    finally:
        security._mpmath_lock.release()
        if response is not None:
            response.close()
    assert ended.wait(2)
    assert security._mpmath_lock.acquire(timeout=2)
    security._mpmath_lock.release()


@pytest.mark.timeout(10)
def test_disconnect_interrupts_running_compute_and_releases_lock(client, monkeypatch):
    from app_web.blueprints import pages
    from app_web.security import mpmath_synchronized, _mpmath_lock
    from shared.cancellation import check_cancelled
    entered, stopped = threading.Event(), threading.Event()

    @mpmath_synchronized
    def slow(*args, **kwargs):
        entered.set()
        try:
            while True:
                check_cancelled()
        finally:
            stopped.set()

    monkeypatch.setattr(pages, '_run_statistics', slow)
    response = post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}, buffered=False)
    assert response.status_code == 200
    assert entered.wait(2)
    response.close()
    assert stopped.wait(2)
    assert _mpmath_lock.acquire(timeout=2)
    _mpmath_lock.release()


@pytest.mark.parametrize('page,form', [
    ('extrapolation', {'data_text': 'A B C\n1 2 3', 'mp_precision': '1001'}),
    ('fit', {'fit_data_text': 'x y\n1 2', 'fit_mp_precision': '1001'}),
    ('error', {'uncert_data_text': 'A\n1', 'error_formula': 'A', 'error_mp_precision': '1001'}),
    ('roots', {'root_equations': 'x-1', 'root_unknowns': 'x=1', 'root_mp_precision': '1001'}),
    ('stats', {'stats_data_text': 'A\n1\n2', 'stats_mp_precision': '1001'}),
    ('stats', {'stats_data_text': 'A\n1\n2', 'stats_workflow': 'bootstrap_confidence_intervals', 'stats_bootstrap_resamples': '9999999'}),
])
def test_budget_rejected_before_starting_thread(client, monkeypatch, page, form):
    monkeypatch.setenv('DATALAB_WEB_MAX_DPS', '1000')
    def forbidden(*args, **kwargs):
        pytest.fail('over-budget request started a computation thread')
    monkeypatch.setattr(threading.Thread, 'start', forbidden)
    frames = events(post(client, '/api/run/' + page, form))
    assert [event for event, _ in frames] == ['result']
    assert 'class="flash error"' in frames[0][1]['html']


def test_upload_is_consumed_on_request_thread(client, monkeypatch):
    from app_web.logic import common
    original = common._extract_named_text
    calls = []
    def extract(*args, **kwargs):
        calls.append(threading.get_ident())
        return original(*args, **kwargs)
    monkeypatch.setattr(common, '_extract_named_text', extract)
    html = events(post(client, '/api/run/stats', {'stats_use_file': '1', 'stats_data_file': (io.BytesIO(b'A\n1\n2'), 'data.txt')}))[-1][1]['html']
    assert 'stats-result-csv-btn' in html
    assert calls == [threading.get_ident()]


@pytest.mark.timeout(10)
def test_lock_release_controls_computing_event(client, monkeypatch):
    from app_web import security
    from app_web.blueprints import stream
    from app_web.logic import statistics
    entered = threading.Event()
    original = statistics._run_statistics
    def observe(*args, **kwargs):
        entered.set()
        return original(*args, **kwargs)
    monkeypatch.setattr(statistics, '_run_statistics', observe)
    monkeypatch.setattr(stream, 'KEEP_ALIVE_SECONDS', 0.01)
    assert security._mpmath_lock.acquire(timeout=2)
    response = None
    try:
        response = post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}, buffered=False)
        iterator = iter(response.response)
        assert next(iterator).startswith(b'event: queued\n')
        assert entered.wait(2)
        assert next(iterator) == b': keep-alive\n\n'
    finally:
        security._mpmath_lock.release()
    try:
        assert next(iterator).startswith(b'event: stage\ndata: {"stage": "computing"}')
        rest = b''.join(iterator)
        assert b'event: result' in rest
    finally:
        response.close()


def test_stream_worker_does_not_inherit_flask_globals_and_renderer_does(client, monkeypatch):
    from flask import has_request_context, has_app_context
    from app_web.blueprints import stream
    original_compute, original_render = stream.compute_page, stream.render_page
    observed = []
    def compute(job):
        observed.append(('compute', has_request_context(), has_app_context()))
        return original_compute(job)
    def render(*args):
        observed.append(('render', has_request_context(), has_app_context()))
        return original_render(*args)
    monkeypatch.setattr(stream, 'compute_page', compute)
    monkeypatch.setattr(stream, 'render_page', render)
    frames = events(post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}))
    assert frames[-1][0] == 'result'
    assert observed == [('compute', False, False), ('render', True, True)]


def test_render_infrastructure_error_emits_safe_error_event(client, monkeypatch, caplog):
    from app_web.blueprints import stream
    def fail(*args):
        raise RuntimeError('INTERNAL_SENTINEL')
    monkeypatch.setattr(stream, 'render_page', fail)
    frames = events(post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}))
    assert frames[-1][0] == 'error'
    assert ' / ' in frames[-1][1]['message']
    assert 'INTERNAL_SENTINEL' not in str(frames)
    assert any(record.exc_info for record in caplog.records)


def test_thread_start_failure_emits_safe_error(client, monkeypatch):
    def fail(*args):
        raise RuntimeError('INTERNAL_SENTINEL')
    monkeypatch.setattr(threading.Thread, 'start', fail)
    frames = events(post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}))
    assert [event for event, _ in frames] == ['error']
    assert 'INTERNAL_SENTINEL' not in str(frames)


@pytest.mark.parametrize('workflow,extra', [
    ('bootstrap_confidence_intervals', {'stats_bootstrap_resamples': '100', 'stats_bootstrap_seed': '3'}),
    ('grouped_statistics', {'stats_group_column': 'G'}),
    ('hypothesis_tests', {}),
    ('time_series_rolling', {}),
    ('covariance_correlation', {'stats_value_columns': 'A,B'}),
])
def test_advanced_workflows_stream_preserves_post(client, workflow, extra):
    form = {'stats_workflow': workflow, 'stats_data_text': 'G A B\nx 1 2\nx 2 3\ny 3 6\ny 4 7', 'stats_value_columns': 'A', **extra}
    plain = post(client, '/stats', form).get_data(as_text=True)
    frames = events(post(client, '/api/run/stats', form))
    assert ('stage', {'stage': 'latex'}) in frames
    assert 'stats-result-csv-btn' in frames[-1][1]['html']
    assert frames[-1][1]['html'] == plain


def test_stream_consumes_prior_flashes_before_headers(client):
    with client.session_transaction() as session:
        session['_flashes'] = [('error', 'PREVIOUS_FLASH')]
    frames = events(post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}))
    assert 'PREVIOUS_FLASH' in frames[-1][1]['html']
    with client.session_transaction() as session:
        assert not session.get('_flashes')
    assert 'PREVIOUS_FLASH' not in client.get('/stats').get_data(as_text=True)
