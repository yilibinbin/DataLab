"""Behavioral regressions for review round 1 (core, CSV and rendered DOM)."""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest
from shared.precision import precision_guard
from tests.test_fd_l8a_review1 import BASE, client as _client_fixture, post

client = _client_fixture


class DOM(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = {}
        self.select = None
        self.selected = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.elements[attrs['id']] = attrs
        if tag == 'select':
            self.select = attrs.get('name')
        if tag == 'option' and self.select:
            if 'selected' in attrs or self.select not in self.selected:
                self.selected[self.select] = attrs.get('value')

    def handle_endtag(self, tag):
        if tag == 'select':
            self.select = None


def decode_csv(encoded):
    return list(csv.DictReader(io.StringIO(encoded)))


@pytest.mark.parametrize('workflow,data,extra', [
    ('grouped_statistics', 'G A\nX 1\nX 3\nY 7\nY 9', {'stats_group_column': 'G'}),
    ('time_series_rolling', 't A\n0 1\n1 2\n2 3', {'stats_time_series_time_column': 't'}),
    ('covariance_correlation', 'A B\n1 2\n2 4\n3 6', {'stats_value_columns': 'A,B'}),
    ('bootstrap_confidence_intervals', 'A B\n1 2\n2 4\n3 6', {'stats_value_columns': 'A,B', 'stats_bootstrap_resamples': '100', 'stats_bootstrap_seed': '42'}),
    ('hypothesis_tests', 'A B\n1 2\n2 4\n3 6', {'stats_hypothesis_test': 'welch_t', 'stats_hypothesis_b_column': 'B'}),
    ('hypothesis_tests', 'A B\n10 12\n20 18', {'stats_hypothesis_test': 'chi_square_gof', 'stats_hypothesis_b_column': 'B'}),
])
def test_result_table_matches_all_core_csv_fields(monkeypatch, workflow, data, extra):
    import app_web.logic.statistics_advanced as advanced
    from datalab_core.statistics import build_statistics_result_snapshot, render_statistics_snapshot_outputs
    from datalab_core.statistics_workflow_requests import merge_statistics_workflow_payloads
    real_factory = advanced.create_core_session_service
    payloads = []
    class Recorder:
        def submit(self, request):
            result = real_factory().submit(request)
            payloads.append(result.payload)
            return result
    monkeypatch.setattr(advanced, 'create_core_session_service', Recorder)
    result = advanced._run_advanced_statistics(data, {**BASE, 'stats_workflow': workflow, 'stats_value_columns': 'A', **extra})
    with precision_guard(60):
        payload = merge_statistics_workflow_payloads(workflow, payloads) if workflow in {'bootstrap_confidence_intervals', 'time_series_rolling'} else payloads[0]
        snapshot = build_statistics_result_snapshot('statistics_bootstrap' if workflow == 'bootstrap_confidence_intervals' else workflow, payload, precision={'compute_digits': 60, 'uncertainty_digits': 1})
        _, core_rows, core_headers = render_statistics_snapshot_outputs(snapshot)
    # Direct core render is the numerical oracle, preserving ALL identity fields.
    assert result.result['table_headers'] == core_headers
    expected = [{key: str(row.get(key, '') if row.get(key) is not None else '') for key in core_headers} for row in core_rows]
    assert decode_csv(result.csv_data) == expected
    assert result.result['table_rows'] == [row for row in core_rows if not str(row.get('metric', '')).startswith(('diagnostic', 'warning'))]
    if workflow == 'time_series_rolling':
        assert core_rows[-1]['value'] == '2.0'
        assert result.result['diagnostics']
    if workflow == 'bootstrap_confidence_intervals':
        repeat = advanced._run_advanced_statistics(data, {**BASE, 'stats_workflow': workflow, **extra})
        assert repeat.csv_data == result.csv_data


@pytest.mark.parametrize('exception,shown', [
    (ValueError('输入无效 <script> / Invalid input <script>'), True),
    (ValueError('INTERNAL_SENTINEL /private/service/details'), False),
    (RuntimeError('内部错误 / INTERNAL_SENTINEL'), False),
])
def test_error_allowlist_and_logging(client, monkeypatch, caplog, exception, shown):
    import app_web.blueprints.pages as pages
    def fail(*args, **kwargs):
        raise exception
    monkeypatch.setattr(pages, '_run_statistics', fail)
    html = post(client, {'stats_workflow': 'grouped_statistics', 'stats_data_text': 'A\n1'}).get_data(as_text=True)
    if shown:
        assert 'Invalid input &lt;script&gt;' in html
        assert '<script> / Invalid input' not in html
    else:
        assert 'INTERNAL_SENTINEL' not in html
        assert any(record.exc_info for record in caplog.records)
        assert 'data-i18n="errors.compute_failed"' in html


def test_allowed_error_is_truncated(client, monkeypatch):
    import app_web.blueprints.pages as pages
    message = '输入错误 / Invalid input ' + 'x' * 600
    def fail(*args, **kwargs):
        raise ValueError(message)
    monkeypatch.setattr(pages, '_run_statistics', fail)
    html = post(client, {'stats_workflow': 'grouped_statistics', 'stats_data_text': 'A\n1'}).get_data(as_text=True)
    assert message[:500] in html
    assert message[:501] not in html


@pytest.mark.parametrize('resamples', ['0', '-1', '99', '100001'])
def test_invalid_bootstrap_never_enters_compute(client, monkeypatch, resamples):
    import app_web.blueprints.pages as pages
    monkeypatch.setenv('DATALAB_WEB_MAX_MC_WORK', '2')
    def forbidden(*args, **kwargs):
        pytest.fail('Invalid bootstrap request reached lock/compute boundary')
    monkeypatch.setattr(pages, '_run_statistics', forbidden)
    html = post(client, {'stats_workflow': 'bootstrap_confidence_intervals', 'stats_bootstrap_resamples': resamples, 'stats_data_text': 'A\n1\n2'}).get_data(as_text=True)
    assert 'Bootstrap resample count' in html


@pytest.mark.parametrize('workflow,field,value', [
    ('hypothesis_tests', 'stats_hypothesis_fitted_parameters', '101'),
    ('time_series_rolling', 'stats_time_series_window_size', '100001'),
    ('time_series_rolling', 'stats_time_series_min_periods', '0'),
])
def test_shared_bounds_before_compute(client, monkeypatch, workflow, field, value):
    import app_web.blueprints.pages as pages
    def forbidden(*args, **kwargs):
        pytest.fail('Out-of-range option reached compute boundary')
    monkeypatch.setattr(pages, '_run_statistics', forbidden)
    html = post(client, {'stats_workflow': workflow, 'stats_hypothesis_test': 'chi_square_gof', field: value, 'stats_data_text': 'A B\n1 2\n2 3'}).get_data(as_text=True)
    assert ' / ' in html


def test_two_posts_preserve_ewma_request(client, monkeypatch):
    import app_web.logic.statistics_advanced as advanced
    original = advanced.create_core_session_service
    requests = []
    class Recorder:
        def submit(self, request):
            requests.append(request)
            return original().submit(request)
    monkeypatch.setattr(advanced, 'create_core_session_service', Recorder)
    form = {**BASE, 'stats_workflow': 'time_series_rolling', 'stats_value_columns': 'A', 'stats_time_series_method': 'ewma', 'stats_time_series_ewma_parameter': 'span', 'stats_time_series_ewma_value': '3', 'stats_time_series_adjust': '1', 'stats_time_series_alignment': 'center', 'stats_time_series_denominator': 'population', 'stats_matrix_missing_policy': 'pairwise', 'stats_data_text': 'A\n1\n3\n5'}
    first = post(client, form).get_data(as_text=True)
    dom = DOM(first)
    second_form = {**form, **dom.selected}
    if 'checked' not in dom.elements['stats_time_series_adjust']:
        second_form.pop('stats_time_series_adjust')
    post(client, second_form)
    assert len(requests) == 2
    assert requests[0].inputs == requests[1].inputs
    assert requests[0].inputs['span'] == '3'
    assert requests[0].inputs['adjust'] is True


def test_format_controls_and_plots_are_rendered(client, monkeypatch):
    import app_web.logic.statistics_advanced as advanced
    monkeypatch.setattr(advanced, '_render_advanced_plots', lambda *args, **kwargs: ['UE5H'])
    html = post(client, {**BASE, 'stats_workflow': 'bootstrap_confidence_intervals', 'stats_bootstrap_resamples': '100', 'stats_bootstrap_seed': '1', 'stats_generate_plots': '1', 'stats_data_text': 'A\n1\n2'}).get_data(as_text=True)
    dom = DOM(html)
    assert 'stats-fmt-digits' in dom.elements
    assert 'stats-fmt-sci' in dom.elements
    assert 'src="data:image/png;base64,UE5H"' in html


def test_workflow_js_visibility_updates_every_card(client):
    html = client.get('/stats').get_data(as_text=True)
    script = re.search(r'// Toggle weighted.*?// CSV download', html, re.S).group(0)
    # Execute actual rendered event handlers against a minimal DOM, including both cards.
    controls = ['stats_workflow', 'stats_mode', 'stats_bootstrap_target', 'stats_trim_fraction', 'stats_use_weighted_variance', 'stats_use_sample', 'stats_value_columns', 'stats_descriptive_options', 'stats_weighted_options']
    harness = """
const elements = {};
for (const id of IDS) elements[id] = {id, name:id, value:'', hidden:false, style:{}, events:{}, addEventListener(e, f){this.events[e]=f;}, closest(){return null;}};
elements.stats_workflow.value='standard'; elements.stats_mode.value='weighted_sigma';
const document = {getElementById(id){return elements[id] || null;},querySelector(){return null;},querySelectorAll(){return Object.values(elements);}};
SCRIPT
if(elements.stats_weighted_options.style.display === 'none') throw Error('weighted hidden');
elements.stats_workflow.value='bootstrap_confidence_intervals'; elements.stats_bootstrap_target.value='trimmed_mean'; elements.stats_workflow.events.change();
if(elements.stats_descriptive_options.style.display === 'none' || elements.stats_trim_fraction.hidden) throw Error('bootstrap trim hidden');
if(!elements.stats_mode.hidden || !elements.stats_use_weighted_variance.hidden) throw Error('second card not updated');
elements.stats_bootstrap_target.value='mean'; elements.stats_bootstrap_target.events.change();
if(elements.stats_descriptive_options.style.display !== 'none') throw Error('trim not hidden for mean');
elements.stats_workflow.value='grouped_statistics'; elements.stats_workflow.events.change();
if(elements.stats_value_columns.hidden) throw Error('grouped value columns hidden');
""".replace('IDS', json.dumps(controls)).replace('SCRIPT', script)
    node = shutil.which('node')
    if not node:
        pytest.skip('node is not installed')
    result = subprocess.run([node, '-e', harness], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_precision_covers_request_snapshot_and_csv(monkeypatch):
    import app_web.logic.statistics_advanced as advanced
    real = advanced.create_core_session_service
    requests = []
    class Recorder:
        def submit(self, request):
            requests.append(request)
            return real().submit(request)
    monkeypatch.setattr(advanced, 'create_core_session_service', Recorder)
    value = '1.123456789012345678901234567890123456789'
    with precision_guard(15):
        result = advanced._run_advanced_statistics(f'A\n{value}\n{value}', {**BASE, 'stats_workflow': 'time_series_rolling', 'stats_value_columns': 'A', 'stats_time_series_window_size': '1', 'stats_time_series_min_periods': '1'})
        assert requests[0].inputs['values'] == (value, value)
        assert list(csv.DictReader(io.StringIO(result.raw_csv_data)))[0]['A'] == value
        assert list(csv.DictReader(io.StringIO(result.csv_data)))[0]['value'] == value


def test_merge_diagnostics_deduplicates_and_keeps_metadata():
    from datalab_core.statistics_workflow_requests import merge_statistics_workflow_payloads
    a = {'columns': [{'value_column': 'A'}], 'value_columns': ['A'], 'diagnostics': [{'code': 'common'}], 'sigma_columns': {'A': 'SA'}, 'uncertainty_assumptions': {'A': 'independent'}}
    b = {'columns': [{'value_column': 'B'}], 'value_columns': ['B'], 'diagnostics': [{'code': 'common'}, {'code': 'b_only'}], 'sigma_columns': {'B': 'SB'}, 'uncertainty_assumptions': {'B': 'independent'}}
    merged = merge_statistics_workflow_payloads('time_series_rolling', [a, b])
    assert merged['diagnostics'] == [{'code': 'common'}, {'code': 'b_only'}]
    assert merged['value_columns'] == ['A', 'B']
    assert merged['sigma_columns'] == {'A': 'SA', 'B': 'SB'}
    assert merged['uncertainty_assumptions'] == {'A': 'independent', 'B': 'independent'}
    assert len(a['columns']) == 1


@pytest.mark.parametrize('columns', ['', 'A,A', 'missing'])
def test_shared_column_validation_is_bilingual(columns):
    from datalab_core.statistics_workflow_requests import build_matrix_statistics_request, MatrixStatisticsOptions
    with pytest.raises(ValueError, match=' / '):
        build_matrix_statistics_request(headers=('A', 'B'), rows=(('1', '2'),), value_columns=columns, options=MatrixStatisticsOptions())


def test_diagnostics_are_separate_from_result_records():
    from app_web.logic.statistics_advanced import _run_advanced_statistics
    result = _run_advanced_statistics('G,A\nX,1\nX,\nY,3\nY,5', {**BASE, 'stats_workflow': 'grouped_statistics', 'stats_group_column': 'G', 'stats_value_columns': 'A'})
    assert result.result['diagnostics']
    assert not any(str(row.get('metric', '')).startswith(('diagnostic', 'warning')) for row in result.result['table_rows'])


def test_template_rows_render_core_identity_and_values(client):
    html = post(client, {**BASE, 'stats_workflow': 'grouped_statistics', 'stats_group_column': 'G', 'stats_value_columns': 'A', 'stats_data_text': 'G A\nX 1\nX 3\nY 7\nY 9'}).get_data(as_text=True)
    table = re.search(r'<table id="stats-advanced-results">(.*?)</table>', html, re.S).group(1)
    rows = re.findall(r'<tr>(.*?)</tr>', table, re.S)
    cells = [re.findall(r'<td[^>]*>(.*?)</td>', row, re.S) for row in rows]
    assert any('X' in row and 'mean' in row and '2.0' in row for row in cells)
    assert any('Y' in row and 'mean' in row and '8.0' in row for row in cells)
