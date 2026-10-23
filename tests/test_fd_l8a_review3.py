"""Round 3: the standard statistics parser must not wrap internal error text into a bilingual user message."""
from __future__ import annotations

import pytest

from tests.test_fd_l8a_review1 import client as _client_fixture, post

client = _client_fixture


@pytest.mark.parametrize('error', [
    ValueError('INTERNAL_SENTINEL / private service detail'),
    RuntimeError('INTERNAL_SENTINEL / private service detail'),
])
def test_standard_parser_does_not_echo_inner_exception_text(client, monkeypatch, error):
    from app_web.logic import statistics

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(statistics, 'parse_uncertainty_format', fail)
    html = post(client, {'stats_workflow': 'standard', 'stats_data_text': 'A\n1\n2'}).get_data(as_text=True)
    assert 'INTERNAL_SENTINEL' not in html
    assert 'private service detail' not in html


def test_standard_parser_runtime_error_is_logged_with_generic_key(client, monkeypatch, caplog):
    from app_web.logic import statistics

    def fail(*args, **kwargs):
        raise RuntimeError('INTERNAL_SENTINEL')

    monkeypatch.setattr(statistics, 'parse_uncertainty_format', fail)
    html = post(client, {'stats_workflow': 'standard', 'stats_data_text': 'A\n1\n2'}).get_data(as_text=True)
    assert 'data-i18n="errors.compute_failed"' in html
    assert any(record.exc_info for record in caplog.records)


@pytest.mark.parametrize('data,expected,absent', [
    ('A\nabc', 'Could not parse number on line 2: abc', '无法识别的不确定度格式'),
    ('A B\n1 x', 'Could not parse line 2 as numbers: 1 x', 'mpf'),
    ('A B\n1 inf', 'Uncertainty on line 2 is not finite: inf', 'Could not parse line'),
])
def test_standard_parser_user_errors_stay_specific(client, data, expected, absent):
    html = post(client, {'stats_workflow': 'standard', 'stats_data_text': data}).get_data(as_text=True)
    assert expected in html
    assert absent not in html
