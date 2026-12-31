"""L8b review round 1: every worker exit ends the stream; upload I/O and comparison errors stay specific."""
import io
import json

import pytest

from tests.test_fd_l8b_stream import client as _client_fixture, events, post

client = _client_fixture


class _WorkerAbort(BaseException):
    """Stands in for SystemExit/KeyboardInterrupt raised inside the compute thread."""


def _frames_until_terminal(response, limit=200):
    """Read SSE frames until result/error; fail instead of looping on keep-alives."""
    buffer = ''
    seen = []
    for chunk in response.response:
        buffer += chunk.decode('utf-8') if isinstance(chunk, bytes) else chunk
        while '\n\n' in buffer:
            frame, buffer = buffer.split('\n\n', 1)
            seen.append(frame)
            if frame.startswith('event: result') or frame.startswith('event: error'):
                response.close()
                return seen
        if len(seen) >= limit:
            break
    response.close()
    pytest.fail(f'stream never reached a terminal frame: {seen[-3:]}')


@pytest.mark.parametrize('error', [
    pytest.param('cancelled', id='core-job-cancelled'),
    pytest.param('base', id='base-exception'),
])
def test_every_worker_exit_ends_the_stream(client, monkeypatch, error):
    from app_web.blueprints import stream
    from shared.cancellation import CoreJobCancelled

    def fail(job):
        raise CoreJobCancelled('INTERNAL_SENTINEL') if error == 'cancelled' else _WorkerAbort('INTERNAL_SENTINEL')

    monkeypatch.setattr(stream, 'compute_page', fail)
    monkeypatch.setattr(stream, 'KEEP_ALIVE_SECONDS', 0.01)
    response = post(client, '/api/run/stats', {'stats_data_text': 'A\n1\n2'}, buffered=False)
    frames = _frames_until_terminal(response)
    terminal = frames[-1]
    assert terminal.startswith('event: result')
    html = json.loads(terminal.split('\ndata: ', 1)[1])['html']
    assert 'INTERNAL_SENTINEL' not in html
    assert 'data-i18n="errors.' in html


@pytest.mark.parametrize('path', ['/stats', '/api/run/stats'])
def test_upload_read_failure_is_a_specific_file_error(client, monkeypatch, path):
    from werkzeug.datastructures import FileStorage

    def broken_read(self, *args, **kwargs):
        raise OSError('INTERNAL_SENTINEL disk detail')

    from werkzeug.test import EnvironBuilder

    data = {
        'stats_data_text': '',
        'stats_use_file': '1',
        'stats_data_file': (io.BytesIO(b'A\n1\n2'), 'values.csv'),
    }
    # Encode the multipart body first so only the server-side read fails.
    environ = EnvironBuilder(path=path, method='POST', data=data, headers={'X-CSRF-Token': 'l8b-token'}).get_environ()
    monkeypatch.setattr(FileStorage, 'read', broken_read, raising=False)
    response = client.open(environ)
    html = response.get_data(as_text=True)
    if path.startswith('/api/'):
        html = events(response)[-1][1]['html']
    assert 'INTERNAL_SENTINEL' not in html
    assert 'values.csv' in html
    assert 'could not be read' in html


@pytest.mark.parametrize('candidates,expected', [
    ('{}', 'JSON list'),
    ('[1]', 'candidates[1]'),
    ('[]', 'at least one candidate'),
    ('', 'must be provided'),
])
@pytest.mark.parametrize('path', ['/fit', '/api/run/fit'])
def test_comparison_candidate_structure_errors_are_specific_and_bilingual(client, path, candidates, expected):
    form = {
        'fit_data_text': 'x y\n1 2\n2 4\n3 6',
        'fit_mode': 'comparison',
        'fit_comparison_candidates': candidates,
    }
    response = post(client, path, form)
    html = response.get_data(as_text=True)
    if path.startswith('/api/'):
        html = events(response)[-1][1]['html']
    assert expected in html
    assert '比较候选' in html
