"""Both presentation paths expose only intentional bilingual ValueErrors."""
import pytest

from tests.test_fd_l8b_stream import CASES, client as client_fixture, events, post

client = client_fixture


@pytest.mark.parametrize('page,path,form,marker', CASES)
@pytest.mark.parametrize('stream', [False, True])
@pytest.mark.parametrize('kind', ['user', 'value', 'runtime'])
def test_shared_error_boundary(client, monkeypatch, caplog, page, path, form, marker, stream, kind):
    from app_web.blueprints import pages
    error = {
        'user': ValueError('输入值无效 <script> / Invalid input <script>'),
        'value': ValueError('INTERNAL_SENTINEL / private service detail'),
        'runtime': RuntimeError('内部错误 / INTERNAL_SENTINEL'),
    }[kind]
    def fail(*args, **kwargs):
        raise error
    runner = {'extrapolation': '_run_extrapolation', 'error': '_run_error_propagation', 'fit': '_run_fit', 'stats': '_run_statistics', 'roots': '_run_root_solving'}[page]
    monkeypatch.setattr(pages, runner, fail)
    response = post(client, '/api/run/' + page if stream else path, form)
    html = events(response)[-1][1]['html'] if stream else response.get_data(as_text=True)
    if kind == 'user':
        assert 'Invalid input &lt;script&gt;' in html
        assert 'data-dual-text="输入值无效 &lt;script&gt; / Invalid input &lt;script&gt;"' in html
    else:
        assert 'INTERNAL_SENTINEL' not in html
        assert 'private service detail' not in html
        assert 'data-i18n="errors.compute_failed"' in html
        assert any(record.exc_info for record in caplog.records)


def test_user_message_is_bounded(client, monkeypatch):
    from app_web.blueprints import pages
    message = '输入错误 / ' + 'x' * 600
    def fail(*args, **kwargs):
        raise ValueError(message)
    monkeypatch.setattr(pages, '_run_statistics', fail)
    html = post(client, '/stats', {'stats_data_text': 'A\n1'}).get_data(as_text=True)
    assert message[:500] in html
    assert message[:501] not in html
