"""Round 2: real route disclosure, EWMA defaults and initial rendered state."""
from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from shared.compute_budget import ComputeBudgetError
from tests.test_fd_l8a_review1 import BASE, client as _client_fixture, post
from tests.test_fd_l8a_review_behavior import DOM

client = _client_fixture


@pytest.mark.parametrize('workflow', ['standard', 'grouped_statistics'])
@pytest.mark.parametrize('error', [
    ValueError('INTERNAL_SENTINEL / private service detail'),
    ValueError('INTERNAL_SENTINEL /private'),
    RuntimeError('内部错误 / INTERNAL_SENTINEL'),
    ComputeBudgetError('INTERNAL_SENTINEL / private service detail'),
])
def test_route_hides_internal_errors(client, monkeypatch, caplog, workflow, error):
    from app_web.blueprints import pages
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(pages, '_run_statistics', fail)
    html = post(client, {'stats_workflow': workflow, 'stats_data_text': 'A\n1\n2'}).get_data(as_text=True)
    assert 'INTERNAL_SENTINEL' not in html
    assert 'private service detail' not in html
    assert 'data-i18n="errors.compute_failed"' in html
    assert any(record.exc_info for record in caplog.records)


@pytest.mark.parametrize('form,expected', [
    ({'stats_workflow': 'time_series_rolling', 'stats_value_columns': 'missing'}, 'not found'),
    ({'stats_workflow': 'standard', 'stats_mp_precision': '2001'}, 'Precision must not exceed'),
    ({'stats_workflow': 'bootstrap_confidence_intervals', 'stats_bootstrap_resamples': '100'}, 'Bootstrap work exceeds'),
])
def test_real_user_errors_remain_visible(client, monkeypatch, form, expected):
    monkeypatch.setenv('DATALAB_WEB_MAX_DPS', '2000')
    monkeypatch.setenv('DATALAB_WEB_MAX_MC_WORK', '1')
    html = post(client, {'stats_data_text': 'A\n1\n2', **form}).get_data(as_text=True)
    assert expected in html


@pytest.mark.parametrize('parameter,expected', [('alpha', '0.5'), ('span', '3')])
@pytest.mark.parametrize('raw', ['', '   '])
def test_web_empty_ewma_matches_legacy_and_computes(parameter, expected, raw, monkeypatch):
    from app_web.logic import statistics_advanced as advanced
    from datalab_core.service_factory import create_core_session_service
    from datalab_core.results import ResultStatus
    from tests import frozen_l8a_statistics_requests as frozen
    captured = []
    class Recorder:
        def submit(self, request):
            captured.append(request)
            return create_core_session_service().submit(request)
    monkeypatch.setattr(advanced, 'create_core_session_service', Recorder)
    result = advanced._run_advanced_statistics('A\n1\n3\n5', {**BASE,
        'stats_workflow': 'time_series_rolling', 'stats_time_series_method': 'ewma',
        'stats_time_series_ewma_parameter': parameter, 'stats_time_series_ewma_value': raw})
    legacy = frozen.legacy_time_series_requests(source_text='A\n1\n3\n5',
        options={'series_method': 'ewma', 'ewma_parameter': parameter, 'ewma_value': raw},
        precision=60, uncertainty_digits=1, parallel={'mode': 'serial'})[0]
    assert captured[0].inputs == legacy.inputs
    assert captured[0].inputs[parameter] == expected
    envelope = create_core_session_service().submit(legacy)
    assert envelope.status == ResultStatus.SUCCEEDED
    assert result.result['table_rows'][-1]['value'] == '3.5'


@pytest.mark.parametrize('workflow,mode,target,trim,weighted', [
    ('standard', 'mean', 'mean', False, False),
    ('standard', 'descriptive', 'mean', True, False),
    ('standard', 'weighted_sigma', 'mean', False, True),
    ('grouped_statistics', 'descriptive', 'mean', True, False),
    ('grouped_statistics', 'weighted_sigma', 'mean', False, True),
    ('bootstrap_confidence_intervals', 'weighted_sigma', 'trimmed_mean', True, False),
    ('bootstrap_confidence_intervals', 'descriptive', 'mean', False, False),
    ('hypothesis_tests', 'descriptive', 'mean', False, False),
    ('covariance_correlation', 'weighted_sigma', 'mean', False, False),
    ('time_series_rolling', 'descriptive', 'mean', False, False),
])
def test_initial_optional_visibility(client, workflow, mode, target, trim, weighted):
    # Empty data intentionally renders POST without running computation.
    html = post(client, {'stats_workflow': workflow, 'stats_mode': mode,
                         'stats_bootstrap_target': target}).get_data(as_text=True)
    dom = DOM(html)
    for key, visible in [('stats_descriptive_options', trim), ('stats_weighted_options', weighted)]:
        assert dom.elements[key]['style'] == ('display:block' if visible else 'display:none')
    for key in ['stats_workflow', 'stats_mp_precision']:
        assert 'disabled' not in dom.elements[key] and 'hidden' not in dom.elements[key]


def test_get_optional_visibility(client):
    dom = DOM(client.get('/stats').get_data(as_text=True))
    assert dom.elements['stats_descriptive_options']['style'] == 'display:none'
    assert dom.elements['stats_weighted_options']['style'] == 'display:none'


def test_template_uses_shared_null_default(client, monkeypatch):
    from app_web.blueprints import pages
    from shared import statistics_workflow_specs as specs
    monkeypatch.setattr(specs, 'HYPOTHESIS_NULL_DEFAULT', '1.25')
    # pages may import the constant; emulate a different shared configuration.
    monkeypatch.setattr(pages, 'HYPOTHESIS_NULL_DEFAULT', '1.25', raising=False)
    dom = DOM(client.get('/stats').get_data(as_text=True))
    assert dom.elements['stats_hypothesis_null']['value'] == '1.25'


def test_ewma_parameter_switch_updates_default_only(client):
    html = client.get('/stats').get_data(as_text=True)
    script = re.search(r'// EWMA parameter defaults.*?// CSV download', html, re.S)
    assert script, 'EWMA parameter switch has no default synchronization'
    harness = '''
const elements = {};
for (const id of ['stats_time_series_ewma_parameter','stats_time_series_ewma_value'])
 elements[id] = {value:id.endsWith('parameter')?'alpha':'0.5',events:{},addEventListener(e,f){this.events[e]=f;}};
const document = {getElementById(id){return elements[id];}};
SCRIPT
const p=elements.stats_time_series_ewma_parameter, v=elements.stats_time_series_ewma_value;
p.value='span'; p.events.change(); if(v.value!=='3') throw Error('span default');
p.value='alpha'; p.events.change(); if(v.value!=='0.5') throw Error('alpha default');
v.value='4'; p.value='span'; p.events.change(); if(v.value!=='4') throw Error('custom overwritten');
v.value=''; p.value='alpha'; p.events.change(); if(v.value!=='0.5') throw Error('empty default');
'''.replace('SCRIPT', script.group(0))
    node = shutil.which('node')
    if not node:
        pytest.skip('node is not installed')
    result = subprocess.run([node, '-e', harness], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('workflow,shown,hidden', [
    ('standard', 'stats_mode', 'stats_group_column'),
    ('grouped_statistics', 'stats_group_column', 'stats_bootstrap_target'),
    ('bootstrap_confidence_intervals', 'stats_bootstrap_target', 'stats_mode'),
    ('hypothesis_tests', 'stats_hypothesis_test', 'stats_use_sample'),
    ('time_series_rolling', 'stats_time_series_method', 'stats_mode'),
    ('covariance_correlation', 'stats_matrix_missing_policy', 'stats_group_column'),
])
def test_initial_workflow_fields_match_js(client, workflow, shown, hidden):
    dom = DOM(post(client, {'stats_workflow': workflow}).get_data(as_text=True))
    assert 'hidden' not in dom.elements[shown]
    assert 'hidden' in dom.elements[hidden]
    assert 'disabled' not in dom.elements[hidden]


@pytest.mark.parametrize('parameter,expected', [('alpha', '0.5'), ('span', '3')])
def test_ewma_blank_post_renders_parameter_default(client, parameter, expected):
    dom = DOM(post(client, {'stats_workflow': 'time_series_rolling',
        'stats_time_series_method': 'ewma', 'stats_time_series_ewma_parameter': parameter,
        'stats_time_series_ewma_value': '', 'stats_data_text': 'A\n1\n3\n5'}).get_data(as_text=True))
    assert dom.elements['stats_time_series_ewma_value']['value'] == expected
    assert dom.selected['stats_time_series_ewma_parameter'] == parameter


@pytest.mark.parametrize('message,allowed', [
    ('English / 中文', False),
    (' / private', False),
    ('中文 / ', False),
    ('English / 中文 / English', False),
    ('中文 / English / detail', True),
])
def test_shared_error_rule_checks_first_segment(message, allowed):
    from app_web.logic.common import is_user_facing_value_error
    assert is_user_facing_value_error(ValueError(message)) is allowed


def test_hidden_workflow_controls_override_author_display_rules(client):
    html = client.get('/stats').get_data(as_text=True)
    # Author .field-label {display:block} / .checkbox {display:flex} override
    # the browser's default [hidden] rule. Require a scoped author override.
    styles = '\n'.join(re.findall(r'<style[^>]*>(.*?)</style>', html, re.S))
    rule = re.search(r'#stats-form\s+\[hidden\]\s*\{([^}]+)\}', styles)
    assert rule, 'Statistics hidden controls lack an author-level display override'
    assert re.search(r'display\s*:\s*none\s*!important\s*;', rule.group(1))
    assert 'id="stats-form"' in html
