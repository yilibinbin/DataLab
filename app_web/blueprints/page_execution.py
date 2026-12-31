"""Shared request preparation and rendering for ordinary and streaming POSTs."""
import logging
from dataclasses import dataclass

from flask import get_flashed_messages, render_template, request

from app_web.logic import common
from .utils import get_lang

_logger = logging.getLogger(__name__)
PAGE_VIEWS = {
    'extrapolation': ('index', '/', 'mp_precision'),
    'error': ('error', '/error', 'error_mp_precision'),
    'fit': ('fit', '/fit', 'fit_mp_precision'),
    'stats': ('stats', '/stats', 'stats_mp_precision'),
    'roots': ('root_solving', '/roots', 'root_mp_precision'),
}


@dataclass
class PreparedPage:
    page: str
    form: object
    context: dict
    lang: str
    data: str = ''
    constants: str = ''
    error: Exception | None = None
    missing_message: str | None = None


def prepare_page(page: str) -> PreparedPage:
    """Read uploaded files and reject budgets before starting any worker."""
    from . import pages
    view, path, precision = PAGE_VIEWS[page]
    form = request.form.copy()
    context = getattr(pages, view + '_context')(form)
    context['page_path'] = path
    context['page_messages'] = list(get_flashed_messages(with_categories=True))
    job = PreparedPage(page, form, context, get_lang())
    if request.method != 'POST':
        return job
    try:
        if page == 'extrapolation':
            job.data = common._extract_data_text(form, request.files, allow_file=context['use_file_checked'])
        elif page != 'roots':
            field = 'uncert' if page == 'error' else page
            job.data = common._extract_named_text(field + '_data_text', field + '_data_file', form, request.files, allow_file=context['use_file_checked'])
        if page == 'error':
            job.constants = common._extract_named_text('constants_text', 'constants_file', form, request.files, allow_file=context['constants_enabled_checked'] and context['constants_use_file_checked'])
        if page == 'roots':
            if not (form.get('root_equations') or '').strip():
                job.missing_message = pages.MISSING_INPUT_MESSAGES['equations']
            elif not (form.get('root_unknowns') or '').strip():
                job.missing_message = pages.MISSING_INPUT_MESSAGES['unknowns']
        elif not job.data:
            job.missing_message = pages.MISSING_INPUT_MESSAGES[{'error': 'error_data', 'fit': 'fit_data'}.get(page, 'data')]
        elif page == 'error' and not (form.get('error_formula') or '').strip():
            job.missing_message = pages.MISSING_INPUT_MESSAGES['formula']
        if job.missing_message:
            return job
        if page == 'error':
            common.validate_web_form_limits(
                form, precision_field=precision, mc_field='error_mc_samples',
                mc_data_text=job.data,
                mc_constants_text=job.constants if context['constants_enabled_checked'] else '',
                mc_formula=form.get('error_formula') or '', mc_default_samples=5000,
                mc_work_enabled=common.is_monte_carlo_method(form.get('error_propagation_method')),
            )
        elif page == 'roots':
            common.validate_web_form_limits(
                form,
                precision_field=precision,
                mc_field='root_mc_samples',
                mc_default_samples=2000,
                mc_sample_limit=50_000,
                mc_work_enabled=common.is_monte_carlo_method(form.get('root_uncertainty_method')),
                # The core budgets samples x roots, one root per unknown for systems.
                mc_work_multiplier=max(1, sum(
                    bool(line.strip()) for line in (form.get('root_unknowns') or '').splitlines()
                )),
                mc_work_limit=50_000,
            )
        else:
            common.validate_web_form_limits(form, precision_field=precision)
        if page == 'stats':
            job.form = pages._validate_statistics_advanced_limits(job.data, form)
    except Exception as exc:
        job.error = exc
    return job


def compute_page(job: PreparedPage):
    """Pure compute boundary: no Flask request, application or session globals."""
    from . import pages
    if job.page == 'extrapolation':
        return pages._run_extrapolation(job.data, job.form, lang=job.lang)
    if job.page == 'error':
        return pages._run_error_propagation(job.data, job.constants, job.form, lang=job.lang)
    if job.page == 'fit':
        return pages._run_fit(job.data, job.form)
    if job.page == 'stats':
        return pages._run_statistics(job.data, job.form, lang=job.lang)
    return pages._run_root_solving(job.form, lang=job.lang)


def render_page(job: PreparedPage, result=None, error=None) -> str:
    from .pages import _error_key_for_exception
    error = error or job.error
    if job.missing_message:
        job.context['page_messages'].append(('error', job.missing_message))
    elif error is not None:
        if common.is_user_facing_value_error(error):
            job.context['page_messages'].append(('error', str(error)[:500]))
        else:
            _logger.error('Web %s request failed', job.page, exc_info=(type(error), error, error.__traceback__))
            job.context['page_messages'].append(('error', 'i18n:' + _error_key_for_exception(error)))
    if result is not None:
        job.context.update(result=result, warnings=result.warnings)
    template = 'index' if job.page == 'extrapolation' else job.page
    return render_template(template + '.html', **job.context)


def serve_page(page: str):
    job = prepare_page(page)
    result = None
    if request.method == 'POST' and not job.error and not job.missing_message:
        try:
            result = compute_page(job)
        except Exception as exc:
            job.error = exc
    return render_page(job, result)
