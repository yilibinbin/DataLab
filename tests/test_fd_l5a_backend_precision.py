"""Real POST -> rendered raw values -> real download handlers, at 80 dps."""

from __future__ import annotations

import csv
import io

import mpmath as mp
import pytest

from fd_l5a_support import make_client, parse_page, post_form, run_node
from shared.precision import precision_guard


def _case(page):
    from datalab_core.extrapolation import build_extrapolation_request, extrapolation_payload_to_results
    from datalab_core.results import ResultStatus
    from datalab_core.service_factory import create_core_session_service
    from datalab_core.statistics import build_statistics_requests, statistics_payload_to_compute_result
    from datalab_core.uncertainty import build_uncertainty_request, uncertainty_payload_to_results
    from shared.uncertainty import UncertainValue

    with precision_guard(80):
        if page == "/":
            form = {"data_text": "A B C\n2 3 4", "method": "custom", "custom_formula": "Sqrt(A)", "mp_precision": "80"}
            request = build_extrapolation_request(
                headers=["A", "B", "C"], rows=[[mp.mpf(2), mp.mpf(3), mp.mpf(4)]],
                method="custom", method_options={"custom_formula": "Sqrt(A)"}, precision_digits=80,
            )
        elif page == "/error":
            form = {"uncert_data_text": "x\n2(1)", "error_formula": "Sqrt(x)", "error_mp_precision": "80"}
            request = build_uncertainty_request(
                headers=["x"], rows=[[UncertainValue(mp.mpf(2), mp.mpf(1))]],
                formula="Sqrt(x)", precision_digits=80,
            )
        else:
            values = [mp.sqrt(2), mp.sqrt(3), mp.sqrt(5)]
            sigma = mp.mpf(1) / 7
            text = "value sigma\n" + "\n".join(f"{mp.nstr(v, 80)} {mp.nstr(sigma, 80)}" for v in values)
            # Reparse the submitted decimal strings, just as the web input does.
            rows = [[mp.mpf(line.split()[0])] for line in text.splitlines()[1:]]
            sigmas = [[mp.mpf(mp.nstr(sigma, 80))] for _ in rows]
            form = {"stats_data_text": text, "stats_mp_precision": "80", "stats_mode": "mean_sample"}
            request = build_statistics_requests(
                headers=["value"], rows=rows, sigma_rows=sigmas, value_col="value",
                stats_mode="mean_sample", precision_digits=80,
            )[0].request
        result = create_core_session_service().submit(request)
        assert result.status is ResultStatus.SUCCEEDED, result.payload
        if page == "/":
            value = extrapolation_payload_to_results(result.payload)[0].value
        elif page == "/error":
            value = uncertainty_payload_to_results(result.payload)[0].value
        else:
            value = statistics_payload_to_compute_result(result.payload, result.warnings)["mean"]
        expected = mp.nstr(value, 80)
        expected_raw = [mp.nstr(rows[0][0], 80), mp.nstr(sigmas[0][0], 80)] if page == "/stats" else []
    return form, expected, expected_raw


@pytest.mark.parametrize("page", ["/", "/error", "/stats"])
def test_backend_80_digit_raw_values_and_downloads(page):
    form, expected, expected_raw = _case(page)
    response = post_form(make_client(), page, form)
    assert response.status_code == 200
    result = run_node(
        """
const h = H.createHarness({
  body: PAYLOAD.page.body, staticRoot: STATIC_ROOT,
  globals: { DataLabSpreadsheet: class { constructor() {} } },
});
await h.runPageScripts(PAYLOAD.page.scripts, ['js/i18n.js', 'js/number_format.js']);
await h.domContentLoaded();
const raw = h.$$('.fmt-number[data-raw]').map(el => el.dataset.raw);
const downloads = [];
for (const id of PAYLOAD.buttons) {
  const button = h.$('#' + id);
  if (!button) throw new Error('Missing download button: ' + id);
  button.click();
  downloads.push(h.blobs.at(-1).text);
}
H.emit({raw, downloads, errors: h.pageErrors});
""",
        {
            "page": parse_page(response.get_data(as_text=True)),
            "buttons": (["stats-result-csv-btn", "stats-result-csv-displayed-btn", "stats-raw-csv-btn"]
                        if page == "/stats" else ["csv-download-btn", "csv-download-displayed-btn"]),
        },
    )
    assert result["errors"] == []
    assert len(expected.replace(".", "").lstrip("-0")) > 50
    assert expected in result["raw"], "rendered data-raw lost computed digits"
    default_cells = [cell for row in csv.reader(io.StringIO(result["downloads"][0])) for cell in row]
    assert expected in default_cells, "default CSV lost computed digits"
    displayed_cells = [cell for row in csv.reader(io.StringIO(result["downloads"][1])) for cell in row]
    # The default non-scientific display uses ten decimal places.
    assert ("1.7941107825" if page == "/stats" else "1.4142135624") in displayed_cells
    assert expected not in displayed_cells
    if expected_raw:
        raw_cells = [cell for row in csv.reader(io.StringIO(result["downloads"][2])) for cell in row]
        assert all(value in raw_cells for value in expected_raw)
