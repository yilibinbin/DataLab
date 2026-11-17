from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client():
    from app_web.server import create_app

    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as session:
        session["csrf_token"] = "r3-token"
    return client


def _node(script: str) -> None:
    node = shutil.which("node") or "/opt/homebrew/bin/node"
    result = subprocess.run(
        [node, "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_spreadsheet_expands_only_nonfixed_headers_on_wide_data_rows() -> None:
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},document:{},Event:function(){}};vm.createContext(context);
vm.runInContext(fs.readFileSync('app_web/static/js/spreadsheet.js','utf8'),context);
function makeSheet(fixedHeaders){
 const sheet=Object.create(context.window.DataLabSpreadsheet.prototype);
 Object.assign(sheet,{minRows:1,minCols:2,fixedHeaders,_headers:[],_rows:[],_modalEl:{classList:{contains:()=>true}},
  _clearNotice(){},_showNotice(){},_render(){this.grid={headers:this._headers.slice(),rows:this._rows.map(row=>row.slice())};}});
 return sheet;
}
const fixed=makeSheet(['x','y']);
assert.equal(fixed.loadFromText('1,2,3'),true);
assert.deepEqual(Array.from(fixed.grid.headers),['x','y']);
assert.deepEqual(Array.from(fixed.grid.rows[0]),['1','2','3']);
const editable=makeSheet(null);
assert.equal(editable.loadFromText('x,y\n1,2,3'),true);
assert.deepEqual(Array.from(editable.grid.headers),['x','y','C']);
assert.deepEqual(Array.from(editable.grid.rows[0]),['1','2','3']);
''')


def test_web_bootstrap_seed_accepts_signed_integer_text_and_is_reproducible() -> None:
    from app_web.logic.common import _parse_bootstrap_seed
    from datalab_core.statistics_bootstrap import (
        normalize_statistics_bootstrap_options,
        run_statistics_bootstrap,
    )
    from mpmath import mp
    from shared.precision import precision_guard

    assert _parse_bootstrap_seed("-1") == -1
    assert _parse_bootstrap_seed("+5") == 5
    assert _parse_bootstrap_seed("9223372036854775807") == 9223372036854775807
    web_seed = _parse_bootstrap_seed("-1")
    desktop_seed = int("-1")
    with precision_guard(30):
        web_options = normalize_statistics_bootstrap_options({"seed": web_seed, "resample_count": 100})
        desktop_options = normalize_statistics_bootstrap_options({"seed": desktop_seed, "resample_count": 100})
        web_result = run_statistics_bootstrap(
            values=[mp.mpf("1"), mp.mpf("2"), mp.mpf("3")], source_row_ids=("1", "2", "3"),
            precision_digits=30, options=web_options,
        )
        desktop_result = run_statistics_bootstrap(
            values=[mp.mpf("1"), mp.mpf("2"), mp.mpf("3")], source_row_ids=("1", "2", "3"),
            precision_digits=30, options=desktop_options,
        )
    assert web_result == desktop_result


@pytest.mark.parametrize("raw", ["1e5", "1.0", "1 0"])
def test_web_bootstrap_seed_rejects_non_integer_text(raw: str) -> None:
    from app_web.logic.common import _parse_bootstrap_seed

    with pytest.raises(ValueError) as exc_info:
        _parse_bootstrap_seed(raw)
    assert " / " in str(exc_info.value)


def test_stream_error_frame_describes_connection_failure_without_resubmission(client, monkeypatch) -> None:
    from app_web.blueprints import stream

    monkeypatch.setattr(stream.threading.Thread, "start", lambda _self: (_ for _ in ()).throw(RuntimeError("boom")))
    response = client.post(
        "/api/run/stats", data={"stats_data_text": "A\n1\n2"},
        headers={"X-CSRF-Token": "r3-token"},
    )
    body = response.get_data(as_text=True)
    assert "进度连接失败。 / Progress connection failed." in body
    assert "重新提交" not in body
    assert "resubmitting" not in body


def test_bootstrap_resample_error_truncates_long_user_input() -> None:
    from shared.statistics_workflow_specs import parse_bootstrap_resample_count

    raw = "9" * 5000
    with pytest.raises(ValueError) as exc_info:
        parse_bootstrap_resample_count(raw)
    message = str(exc_info.value)
    assert raw not in message
    assert "9" * 32 + "…" in message
    assert " / " in message


def test_bootstrap_resample_error_keeps_compact_decimal_form() -> None:
    from shared.statistics_workflow_specs import parse_bootstrap_resample_count

    with pytest.raises(ValueError) as exc_info:
        parse_bootstrap_resample_count("1e1000000000")
    assert "1E+1000000000" in str(exc_info.value)
