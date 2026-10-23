"""Web budget regressions: validation must finish before the compute lock."""
import json
import threading

import pytest


@pytest.fixture
def web_app(monkeypatch):
    from app_web.server import create_app

    monkeypatch.setenv("DATALAB_SSE_DISABLE_RATE_LIMIT", "1")
    app = create_app()
    app.config["TESTING"] = True
    return app


def _while_web_locked(action):
    from app_web.security import _mpmath_lock

    done = threading.Event()
    result = []
    errors = []

    def request():
        try:
            result.append(action())
        except BaseException as exc:
            errors.append(exc)
        finally:
            done.set()

    assert _mpmath_lock.acquire(timeout=5)
    thread = threading.Thread(target=request, daemon=True)
    try:
        thread.start()
        finished = done.wait(2)
    finally:
        _mpmath_lock.release()
        thread.join(10)
    assert not thread.is_alive()
    assert finished, "budget rejection waited for the mpmath lock"
    if errors:
        raise errors[0]
    return result[0]


@pytest.mark.parametrize(("cap", "requested"), [(2000, 1001), (20, 21)])
def test_sse_explicit_over_limit_rejected_before_lock(web_app, monkeypatch, cap, requested):
    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", str(cap))

    def request():
        with web_app.test_client() as client:
            return client.get("/api/fit/stream", query_string={
                "x": "1,2,3", "y": "2,4,6", "model": "polynomial", "precision": requested,
            }).get_data(as_text=True)

    body = _while_web_locked(request)
    assert "event: error" in body
    assert "event: started" not in body
    payload = json.loads(next(line[6:] for line in body.splitlines() if line.startswith("data: ")))
    assert payload["error"] == "BadRequest"
    assert "精度不能超过" in payload["message"]
    assert "Precision must not exceed" in payload["message"]


PAGE_CASES = [
    ("/", "extrapolation", "mp_precision", {"data_text": "x y\n1 2\n2 3"}, 80),
    ("/error", "error_propagation", "error_mp_precision", {"uncert_data_text": "x\n1", "error_formula": "x"}, 16),
    ("/fit", "fitting", "fit_mp_precision", {"fit_data_text": "x y\n1 2\n2 4"}, 80),
    ("/stats", "statistics", "stats_mp_precision", {"stats_data_text": "x\n1\n2"}, 16),
    ("/roots", "root_solving", "root_mp_precision", {"root_equations": "x**2-2", "root_unknowns": "x=1"}, 16),
]


def _post(app, path, form):
    from app_web.security import generate_csrf_token

    with app.test_client() as client:
        token = generate_csrf_token()
        with client.session_transaction() as session:
            session["csrf_token"] = token
        return client.post(path, data={**form, "csrf_token": token}).get_data(as_text=True)


@pytest.mark.parametrize(("path", "module", "field", "form", "default"), PAGE_CASES)
@pytest.mark.parametrize("raw", [None, ""])
@pytest.mark.parametrize("cap", [20, 10])
def test_page_effective_default_precision(web_app, monkeypatch, path, module, field, form, default, raw, cap):
    import importlib
    from contextlib import contextmanager
    from shared.precision import precision_guard

    seen = []

    @contextmanager
    def capture(dps):
        with precision_guard(dps) as effective:
            seen.append(effective)
            raise ValueError("stop after observing actual precision")
            yield  # pragma: no cover

    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", str(cap))
    monkeypatch.setattr(importlib.import_module("app_web.logic." + module), "_precision_guard", capture)
    _post(web_app, path, {**form, **({field: raw} if raw is not None else {})})
    assert seen == [min(default, cap)]


@pytest.mark.parametrize(("path", "module", "field", "form", "default"), PAGE_CASES)
def test_page_explicit_21_rejected_before_lock(web_app, monkeypatch, path, module, field, form, default):
    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", "20")
    body = _while_web_locked(lambda: _post(web_app, path, {**form, field: "21"}))
    assert "Precision must not exceed 20" in body


@pytest.mark.parametrize("raw", [None, "", " "])
def test_sse_default_respects_web_cap(monkeypatch, raw):
    from app_web.blueprints.sse import _parse_precision

    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", "20")
    assert _parse_precision(raw) == 20


@pytest.mark.parametrize("configured", ["1", "0", "-1"])
def test_web_dps_cap_below_minimum_warns_and_uses_ten(monkeypatch, caplog, configured):
    from app_web.logic.common import web_limits

    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", configured)
    assert web_limits()[0] == 10
    assert any("DATALAB_WEB_MAX_DPS" in record.message and record.levelname == "WARNING" for record in caplog.records)


def test_web_mc_referenced_constants_rejected_before_lock(web_app, monkeypatch):
    from app_web.blueprints import pages

    calls = []
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "150")
    original = pages._run_error_propagation

    def run(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(pages, "_run_error_propagation", run)
    _while_web_locked(lambda: _post(web_app, "/error", {
        "uncert_data_text": "x\n1", "constants_text": "c 2",
        "error_constants_enabled": "on", "error_formula": "x+c",
        "error_propagation_method": "mc", "error_mc_samples": "100",
    }))
    assert calls == [], "over-budget request reached the synchronized computation"


def test_mc_work_page_displays_specific_bilingual_budget_error(web_app, monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "150")
    body = _post(web_app, "/error", {
        "uncert_data_text": "x\n1", "constants_text": "c 2",
        "error_constants_enabled": "on", "error_formula": "x+c",
        "error_propagation_method": "mc", "error_mc_samples": "100",
    })
    assert "Monte Carlo 工作量超过上限（200 &gt; 150）" in body
    assert "Monte Carlo work exceeds the limit (200 &gt; 150)" in body
    assert 'data-i18n="errors.compute_failed"' not in body


@pytest.mark.parametrize("raw", [None, ""])
def test_sse_effective_default_enters_guard_at_twenty(web_app, monkeypatch, raw):
    from app_web.blueprints import sse
    from mpmath import mp

    seen = []

    def capture(*args):
        seen.append(mp.dps)
        raise ValueError("stop after observing actual precision")

    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", "20")
    monkeypatch.setattr(sse, "_materialise_mpf_pairs", capture)
    query = {"x": "1,2,3", "y": "2,4,6", "model": "polynomial"}
    if raw is not None:
        query["precision"] = raw
    with web_app.test_client() as client:
        client.get("/api/fit/stream", query_string=query).get_data()
    assert seen == [20]


@pytest.mark.parametrize("formula", ["x+c", "x1+c"])
def test_mc_work_counts_only_referenced_inputs(monkeypatch, formula):
    from app_web.logic.common import validate_web_form_limits
    from shared.compute_budget import ComputeBudgetError

    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "200")
    kwargs = dict(
        precision_field="precision", mc_field="samples", mc_data_text="x unused\n1 3",
        mc_constants_text="c 2\nd 4", mc_formula=formula, mc_work_enabled=True,
    )
    validate_web_form_limits({"samples": "100"}, **kwargs)
    monkeypatch.setenv("DATALAB_WEB_MAX_MC_WORK", "199")
    with pytest.raises(ComputeBudgetError, match=r"200 > 199"):
        validate_web_form_limits({"samples": "100"}, **kwargs)


def test_sse_precision_below_minimum_still_clamps(monkeypatch):
    from app_web.blueprints.sse import _parse_precision

    monkeypatch.setenv("DATALAB_WEB_MAX_DPS", "20")
    assert _parse_precision("1") == 10


@pytest.mark.parametrize(
    ("method", "expected"),
    [("custom", 16), ("quadratic", 16), ("power_law", 80), ("richardson", 80)],
)
def test_extrapolation_default_precision_depends_on_method(web_app, monkeypatch, method, expected):
    import importlib
    from contextlib import contextmanager
    from shared.precision import precision_guard

    seen = []

    @contextmanager
    def capture(dps):
        with precision_guard(dps) as effective:
            seen.append(effective)
            raise ValueError("stop after observing actual precision")
            yield  # pragma: no cover

    monkeypatch.setattr(importlib.import_module("app_web.logic.extrapolation"), "_precision_guard", capture)
    form = {"data_text": "A B C\n1 2 3\n2 3 4", "method": method, "custom_formula": "A+B-C"}
    _post(web_app, "/", form)
    assert seen == [expected]


def test_huge_explicit_precision_gets_bilingual_budget_error():
    from app_web.logic.common import parse_web_precision
    from shared.compute_budget import ComputeBudgetError

    with pytest.raises(ComputeBudgetError) as excinfo:
        parse_web_precision("1e5000")
    message = str(excinfo.value)
    assert " / " in message and "精度" in message
    assert len(message) < 400
