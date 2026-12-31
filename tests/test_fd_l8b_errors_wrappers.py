"""Exception wrappers must preserve useful input context without laundering internals."""
from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from werkzeug.datastructures import FileStorage

from app_web.logic import common, fitting, root_solving, error_propagation
from shared.bilingual import split_dual
from tests.test_fd_l8b_stream import client as client_fixture, events, post

client = client_fixture
SENTINEL = 'INTERNAL_SENTINEL / private service detail'
SAFE_ERROR = '输入数值必须为正数 / Input value must be positive'
FIT_DATA = 'x y\n1 2\n2 4\n3 6'
CUSTOM_FORM = {'fit_mode': 'custom', 'fit_custom_expr': 'a*x', 'fit_custom_params': '{"a":1}'}
ROOT_FORM = {'root_equations': 'x**2-2', 'root_unknowns': 'x=1'}
LOCATIONS = ['numeric', 'parentheses', 'custom', 'comparison', 'upload_data', 'upload_named']


def _raise(error):
    def fail(*args, **kwargs):
        raise error
    return fail


def _wrapper_call(location, monkeypatch, error):
    fail = _raise(error)
    if location == 'numeric':
        monkeypatch.setattr(fitting, 'mp', SimpleNamespace(mpf=fail))
        return lambda: fitting._parse_fit_data('x\nabc')
    if location == 'parentheses':
        monkeypatch.setattr(fitting, 'parse_uncertainty_format', fail)
        return lambda: fitting._parse_fit_data('x\n1.0(1)')
    if location in {'custom', 'comparison'}:
        monkeypatch.setattr(fitting, 'json', SimpleNamespace(loads=fail))
        if location == 'custom':
            return lambda: fitting._run_fit(FIT_DATA, CUSTOM_FORM)
        return lambda: fitting._parse_comparison_candidates('[{}]')
    uploaded = SimpleNamespace(filename='values.txt', read=fail)
    if location == 'upload_data':
        return lambda: common._extract_data_text({}, {'data_file': uploaded})
    return lambda: common._extract_named_text('fit_data_text', 'fit_data_file', {}, {'fit_data_file': uploaded})


@pytest.mark.parametrize('location', LOCATIONS)
def test_wrappers_do_not_embed_plain_value_error_text(monkeypatch, location):
    invoke = _wrapper_call(location, monkeypatch, ValueError(SENTINEL))
    with pytest.raises(ValueError) as caught:
        invoke()
    assert 'INTERNAL_SENTINEL' not in str(caught.value)
    assert 'private service detail' not in str(caught.value)
    assert common.is_user_facing_value_error(caught.value)


@pytest.mark.parametrize('location', LOCATIONS)
def test_wrappers_propagate_runtime_errors_unchanged(monkeypatch, location):
    error = RuntimeError(SENTINEL)
    invoke = _wrapper_call(location, monkeypatch, error)
    with pytest.raises(RuntimeError) as caught:
        invoke()
    assert caught.value is error


@pytest.mark.parametrize('location', LOCATIONS)
def test_wrappers_embed_safe_bilingual_errors_by_language(monkeypatch, location):
    invoke = _wrapper_call(location, monkeypatch, ValueError(SAFE_ERROR))
    with pytest.raises(ValueError) as caught:
        invoke()
    message = str(caught.value)
    assert message.count(' / ') == 1
    zh, en = split_dual(message)
    assert '输入数值必须为正数' in zh
    assert 'Input value must be positive' in en
    assert 'Input value must be positive' not in zh
    assert '输入数值必须为正数' not in en


@pytest.mark.parametrize('data,expected', [('x\nabc', 'line 2: abc'), ('x\n1.0(bad)', 'line 2: 1.0(bad)')])
def test_real_fitting_number_errors_keep_cell_context(data, expected):
    with pytest.raises(ValueError) as caught:
        fitting._parse_fit_data(data)
    assert expected in str(caught.value)
    assert common.is_user_facing_value_error(caught.value)


def test_real_custom_config_error_remains_specific():
    with pytest.raises(ValueError) as caught:
        fitting._run_fit(FIT_DATA, dict(CUSTOM_FORM, fit_custom_params='[]'))
    assert str(caught.value).count(' / ') == 1
    assert 'Parameter config must be a JSON object' in str(caught.value)


def test_real_comparison_json_error_remains_specific():
    with pytest.raises(ValueError) as caught:
        fitting._parse_comparison_candidates('{')
    assert 'comparison candidates' in str(caught.value)
    assert 'JSON' in str(caught.value)
    assert common.is_user_facing_value_error(caught.value)


@pytest.mark.parametrize('named', [False, True])
def test_real_upload_decode_error_names_file_without_decoder_details(named):
    uploaded = FileStorage(stream=io.BytesIO(b'\xff'), filename='values.txt')
    with pytest.raises(ValueError) as caught:
        if named:
            common._extract_named_text('fit_data_text', 'fit_data_file', {}, {'fit_data_file': uploaded})
        else:
            common._extract_data_text({}, {'data_file': uploaded})
    assert 'values.txt' in str(caught.value)
    assert 'UTF-8' in str(caught.value)
    assert 'codec' not in str(caught.value)


@pytest.mark.parametrize('target', ['build_root_solving_request', 'create_core_session_service'])
def test_root_boundaries_preserve_exception_type(monkeypatch, target):
    error = RuntimeError('内部错误 / INTERNAL_SENTINEL')
    monkeypatch.setattr(root_solving, target, _raise(error))
    with pytest.raises(RuntimeError) as caught:
        root_solving._run_root_solving(ROOT_FORM)
    assert caught.value is error


def _handler_service(error):
    from datalab_core.jobs import JobMode
    from datalab_core.session import SessionService
    return lambda: SessionService(handlers={mode: _raise(error) for mode in JobMode})


@pytest.mark.parametrize('error_type', [RuntimeError, ValueError])
def test_uncertainty_core_failure_respects_error_category(monkeypatch, caplog, error_type):
    monkeypatch.setattr(error_propagation, 'create_core_session_service', _handler_service(error_type(SAFE_ERROR)))
    with pytest.raises(ValueError) as caught:
        error_propagation._run_error_propagation('A\n1.0(1)', '', {'error_formula': 'A*2'})
    if error_type is RuntimeError:
        assert str(caught.value) == 'Error propagation failed.'
        assert any(SAFE_ERROR in record.getMessage() for record in caplog.records)
    else:
        assert str(caught.value) == SAFE_ERROR


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('target', ['build_root_solving_request', 'create_core_session_service'])
@pytest.mark.parametrize('error', [ValueError(SENTINEL), RuntimeError(SENTINEL), RuntimeError('内部错误 / INTERNAL_SENTINEL')])
def test_root_boundary_errors_never_expose_internals(client, monkeypatch, caplog, streaming, target, error):
    monkeypatch.setattr(root_solving, target, _raise(error))
    response = post(client, '/api/run/roots' if streaming else '/roots', ROOT_FORM)
    html = events(response)[-1][1]['html'] if streaming else response.get_data(as_text=True)
    assert 'INTERNAL_SENTINEL' not in html
    assert 'private service detail' not in html
    assert any(record.exc_info for record in caplog.records)


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('location', LOCATIONS)
@pytest.mark.parametrize('error_type', [ValueError, RuntimeError])
def test_wrapper_errors_are_private_in_rendered_pages(client, monkeypatch, caplog, streaming, location, error_type):
    error = error_type(SENTINEL)
    form = {'fit_data_text': FIT_DATA, 'fit_mode': 'polynomial', 'fit_poly_degree': '1'}
    page, path = 'fit', '/fit'
    if location == 'numeric':
        original = fitting.mp.mpf

        def parse(token, *args, **kwargs):
            if token == 'abc':
                raise error
            return original(token, *args, **kwargs)

        monkeypatch.setattr(fitting, 'mp', SimpleNamespace(mpf=parse))
        form['fit_data_text'] = 'x y\n1 abc'
    elif location == 'parentheses':
        monkeypatch.setattr(fitting, 'parse_uncertainty_format', _raise(error))
        form['fit_data_text'] = 'x y\n1 2.0(1)'
    elif location in {'custom', 'comparison'}:
        monkeypatch.setattr(fitting, 'json', SimpleNamespace(loads=_raise(error)))
        if location == 'custom':
            form.update(CUSTOM_FORM)
        else:
            form.update(fit_mode='comparison', fit_comparison_candidates='[{}]')
    else:
        # Invoke the real extractor and catch block with a failing uploaded stream.
        def read_upload(uploaded, size=-1):
            if size != -1:  # Allow Flask's test client to encode the multipart body.
                return uploaded.stream.read(size)
            raise error

        monkeypatch.setattr(FileStorage, 'read', read_upload, raising=False)
        if location == 'upload_data':
            page, path = 'extrapolation', '/'
            form = {'data_file': (io.BytesIO(b'data'), 'values.txt'), 'use_file': '1'}
        else:
            form['fit_data_file'] = (io.BytesIO(b'data'), 'values.txt')
            form['fit_use_file'] = '1'
    response = post(client, '/api/run/' + page if streaming else path, form)
    html = events(response)[-1][1]['html'] if streaming else response.get_data(as_text=True)
    assert 'INTERNAL_SENTINEL' not in html
    assert 'private service detail' not in html
    if error_type is RuntimeError:
        assert any(record.exc_info for record in caplog.records)
    else:
        assert 'data-dual-text=' in html


@pytest.mark.parametrize('streaming', [False, True])
def test_root_real_bad_unknown_keeps_line_context(client, streaming):
    form = dict(ROOT_FORM, root_unknowns='x')
    response = post(client, '/api/run/roots' if streaming else '/roots', form)
    html = events(response)[-1][1]['html'] if streaming else response.get_data(as_text=True)
    assert 'Invalid unknown on line 1' in html


@pytest.mark.parametrize('streaming', [False, True])
@pytest.mark.parametrize('error_type', [ValueError, RuntimeError])
def test_uncertainty_handler_category_reaches_html(client, monkeypatch, caplog, streaming, error_type):
    monkeypatch.setattr(error_propagation, 'create_core_session_service', _handler_service(error_type(SAFE_ERROR)))
    response = post(client, '/api/run/error' if streaming else '/error', {'uncert_data_text': 'A\n1.0(1)', 'error_formula': 'A*2'})
    html = events(response)[-1][1]['html'] if streaming else response.get_data(as_text=True)
    if error_type is RuntimeError:
        assert 'Input value must be positive' not in html
        assert any(SAFE_ERROR in record.getMessage() for record in caplog.records)
    else:
        assert SAFE_ERROR in html
