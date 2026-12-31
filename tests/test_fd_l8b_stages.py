"""Stage callbacks stay local and occur only after acquiring the compute lock."""
import threading
from contextlib import nullcontext

import pytest

from app_web import security
from shared.cancellation import CoreJobCancelled, external_cancellation_scope


def stage_scope(callback):
    # The baseline has no stage reporter; exercise its real lock wrapper first.
    try:
        from app_web.progress import stage_reporting
    except ImportError:
        return nullcontext()
    return stage_reporting(callback)


@pytest.mark.timeout(10)
def test_computing_stage_waits_for_lock_and_is_context_local():
    stages = []
    ready = threading.Event()
    finished = threading.Event()

    @security.mpmath_synchronized
    def compute():
        stages.append('body')

    def worker():
        with stage_scope(stages.append):
            ready.set()
            compute()
        finished.set()

    assert security._mpmath_lock.acquire(timeout=2)
    thread = threading.Thread(target=worker, daemon=True)
    try:
        thread.start()
        assert ready.wait(2)
        assert stages == []
    finally:
        security._mpmath_lock.release()
        thread.join(2)
    assert finished.is_set()
    assert stages == ['computing', 'body']
    compute()
    assert stages == ['computing', 'body', 'body']


def test_cancelled_lock_waiter_never_enters_compute_body():
    calls = []

    @security.mpmath_synchronized
    def compute():
        calls.append(True)

    with external_cancellation_scope(lambda: True):
        with pytest.raises(CoreJobCancelled):
            compute()
    assert calls == []
    assert security._mpmath_lock.acquire(timeout=2)
    security._mpmath_lock.release()


@pytest.mark.parametrize('module,runner,args', [
    ('extrapolation', '_run_extrapolation', ('A B C\n1 2 3', {'method': 'custom', 'custom_formula': 'A+B+C'})),
    ('error_propagation', '_run_error_propagation', ('A\n1.0(1)', '', {'error_formula': 'A*2'})),
    ('fitting', '_run_fit', ('x y\n1 2\n2 4\n3 6', {'fit_mode': 'polynomial', 'fit_poly_degree': '1'})),
    ('statistics', '_run_statistics', ('A\n1\n2\n3', {})),
    ('root_solving', '_run_root_solving', ({'root_equations': 'x**2-2', 'root_unknowns': 'x=1'},)),
])
def test_real_runner_reports_output_stage(module, runner, args):
    import importlib
    stages = []
    with stage_scope(stages.append):
        getattr(importlib.import_module('app_web.logic.' + module), runner)(*args)
    assert stages[0:1] == ['computing']
    assert 'latex' in stages


def test_advanced_statistics_reports_optional_outputs(monkeypatch):
    from app_web.logic import statistics_advanced as advanced
    stages = []
    monkeypatch.setattr(advanced, 'compile_latex_safe', lambda *args: b'%PDF-test')
    monkeypatch.setattr(advanced, '_render_advanced_plots', lambda *args, **kwargs: ['plot'])
    with stage_scope(stages.append):
        result = advanced._run_advanced_statistics('A\n1\n2\n3', {
            'stats_workflow': 'time_series_rolling', 'stats_value_columns': 'A',
            'stats_compile_pdf': '1', 'stats_generate_plots': '1',
        })
    assert result.pdf_b64 and result.plot_b64
    assert stages == ['computing', 'latex', 'pdf', 'plots']


@pytest.mark.parametrize('module,runner,args,plot_name,pdf_key,plots_key', [
    ('extrapolation', '_run_extrapolation', ('A B C\n1 2 3', {'method': 'custom', 'custom_formula': 'A+B+C'}), '_render_extrapolation_plot', 'compile_pdf', 'generate_plots'),
    ('error_propagation', '_run_error_propagation', ('A\n1.0(1)', '', {'error_formula': 'A*2'}), '_render_contribution_plot', 'error_compile_pdf', 'error_generate_plots'),
    ('statistics', '_run_statistics', ('A\n1\n2\n3', {}), '_render_statistics_plots', 'stats_compile_pdf', 'stats_generate_plots'),
    ('fitting', '_run_fit', ('x y\n1 2\n2 4\n3 6', {'fit_mode': 'polynomial', 'fit_poly_degree': '1'}), 'render_fitting_overview', 'fit_compile_pdf', 'fit_generate_plots'),
])
def test_optional_stage_is_reported_before_output_work(monkeypatch, module, runner, args, plot_name, pdf_key, plots_key):
    import importlib
    logic = importlib.import_module('app_web.logic.' + module)
    stages, calls = [], []
    def pdf(*args):
        assert stages[-1] == 'pdf'
        calls.append('pdf')
        return b'%PDF-test'
    def plot(*args, **kwargs):
        assert stages[-1] == 'plots'
        calls.append('plots')
        return [b'plot'] if module == 'statistics' else b'plot'
    monkeypatch.setattr(logic, 'compile_latex_safe', pdf)
    monkeypatch.setattr(logic, plot_name, plot)
    form = {**args[-1], pdf_key: '1', plots_key: '1'}
    with stage_scope(stages.append):
        getattr(logic, runner)(*args[:-1], form)
    assert sorted(calls) == ['pdf', 'plots']
