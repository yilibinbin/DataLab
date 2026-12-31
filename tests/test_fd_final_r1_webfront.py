"""Final-round Web front regressions for repeated streaming page replacement."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import pytest

from app_web.server import create_app

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "/": ("extrapolation", {"data_text": "A B C\n1 2 3", "method": "custom", "custom_formula": "A+B+C"}),
    "/error": ("error", {"uncert_data_text": "A\n1.0(1)", "error_formula": "A*2"}),
    "/fit": ("fit", {"fit_data_text": "x y\n1 2\n2 4\n3 6", "fit_mode": "polynomial", "fit_poly_degree": "1"}),
    "/stats": ("stats", {"stats_data_text": "A\n1\n2\n3"}),
    "/roots": ("roots", {"root_equations": "x**2-2", "root_unknowns": "x=1"}),
}


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.external: list[str] = []
        self.inline: list[list[str]] = []
        self.ordered: list[tuple[str, object]] = []
        self._current: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attrs = dict(attrs)
            if attrs.get("src"):
                self.external.append(attrs["src"])
                self.ordered.append(("external", attrs["src"]))
            else:
                self._current = []
                self.inline.append(self._current)
                self.ordered.append(("inline", self._current))

    def handle_data(self, data):
        if self._current is not None:
            self._current.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self._current = None


class WorkflowOptions(HTMLParser):
    def __init__(self):
        super().__init__()
        self._in_select = False
        self._capture = False
        self._text: list[str] = []
        self.values: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "select" and attrs.get("id") == "stats_workflow":
            self._in_select = True
        elif tag == "option" and self._in_select:
            self._capture = True
            self._text = []
            self._value = attrs["value"]

    def handle_data(self, data):
        if self._capture:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "option" and self._capture:
            self.values[self._value] = "".join(self._text).strip()
            self._capture = False
        elif tag == "select" and self._in_select:
            self._in_select = False


def _node(script: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", encoding="utf-8", delete=False) as handle:
        handle.write(script)
        script_path = Path(handle.name)
    try:
        completed = subprocess.run([node, str(script_path)], cwd=ROOT, capture_output=True, text=True, timeout=30)
    finally:
        script_path.unlink(missing_ok=True)
    assert completed.returncode == 0, completed.stdout + completed.stderr


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("result_page", [False, True])
def test_rendered_page_scripts_can_run_twice_in_same_global(path, result_page, monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1")
    app = create_app()
    page, form = PAGES[path]
    with app.test_client() as client:
        initial = client.get(path)
        if result_page:
            with client.session_transaction() as session:
                csrf = session["csrf_token"]
            response = client.post(path, data=form, headers={"X-CSRF-Token": csrf})
        else:
            response = initial
    assert response.status_code == 200
    scripts = Scripts()
    scripts.feed(response.get_data(as_text=True))
    sources = []
    for kind, item in scripts.ordered:
        if kind == "inline":
            sources.append("".join(item))
            continue
        url = item
        if "cdn." in url or url.endswith("vendor/socket.io.min.js"):
            continue
        static_path = url.split("/static/", 1)[-1]
        assert "/static/" in url
        sources.append((ROOT / "app_web/static" / static_path).read_text())
    _node(
        "const fs=require('node:fs'),vm=require('node:vm');\n"
        f"const sources={sources!r};\n"
        "const context={console,setTimeout,clearTimeout,setInterval,clearInterval,URL,URLSearchParams,"
        "TextEncoder,TextDecoder,Blob,AbortController,ReadableStream,FormData,fetch:async()=>{throw Error('stub')},"
        "window:{location:{search:'',pathname:'/',href:'http://localhost/'},addEventListener(){},"
        "dispatchEvent(){},history:{replaceState(){}},setTimeout,clearTimeout,setInterval,clearInterval},"
        "document:{readyState:'loading',addEventListener(){},querySelector(){return null},"
        "querySelectorAll(){return []},getElementById(){return null},createElement(){return {}}},"
        "localStorage:{getItem(){return null},setItem(){}}}; vm.createContext(context);\n"
        "for(let pass=0;pass<2;pass++) for (const [i,source] of sources.entries()) {"
        "try { vm.runInContext(source,context,{filename:'script-'+i}); } catch(e) {"
        "if (e.name==='SyntaxError' && /already been declared/.test(e.message)) throw e; }}"
    )


def test_referenced_classic_scripts_have_no_redeclared_global_lexicals(monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    sources = set()
    with app.test_client() as client:
        for path in PAGES:
            scripts = Scripts()
            scripts.feed(client.get(path).get_data(as_text=True))
            sources.update("".join(code) for code in scripts.inline)
            for url in scripts.external:
                if url.startswith("/static/") and not url.endswith("vendor/socket.io.min.js"):
                    sources.add((ROOT / "app_web/static" / url.removeprefix("/static/")).read_text())
    _node(
        "const vm=require('node:vm');\n"
        f"const sources={sorted(sources)!r};\n"
        "const context={window:{},document:{readyState:'loading',addEventListener(){},querySelector(){return null},"
        "querySelectorAll(){return []},getElementById(){return null}},localStorage:{getItem(){return null}}};"
        "vm.createContext(context); for (const source of sources) { new vm.Script(source); for(let pass=0;pass<2;pass++) {"
        "try { vm.runInContext(source,context); } catch(e) { if(e.name==='SyntaxError' && /already been declared/.test(e.message)) throw e; }}"
        "}"
    )


def test_collab_dialog_uses_only_defined_css_variables():
    css = (ROOT / "app_web/static/style.css").read_text()
    definitions = set(re.findall(r"(--[\w-]+)\s*:", css))
    references = set(re.findall(r"var\(\s*(--[\w-]+)", css))
    assert references <= definitions
    assert "var(--panel" not in css


def test_stream_progress_is_offset_below_navigation():
    css = (ROOT / "app_web/static/style.css").read_text()
    assert re.search(r"\.stream-progress\s*\{[^}]*top:\s*var\(--topbar-offset\)", css)
    assert re.search(r"--topbar-offset:\s*[1-9][\d.]*rem", css)


def test_stats_workflow_labels_and_conditional_hints(monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    for lang, visible_label in [("zh", "常规统计"), ("en", "Standard statistics")]:
        with app.test_client() as client:
            html = client.get(f"/stats?lang={lang}").get_data(as_text=True)
        options = WorkflowOptions()
        options.feed(html)
        assert 'data-dual-text="常规统计 / Standard statistics"' in html
        assert options.values["standard"] == visible_label
        assert 'data-i18n="stats.modeMean"' in html
    assert "stats_value_columns_hint" in html
    stats_template = (ROOT / "app_web/templates/stats.html").read_text()
    assert "stats.sampleHint" in stats_template
    assert "stats_value_columns_hint" in stats_template
    assert re.search(r"data-stats-workflow-field=\"stats_use_sample\"\s+\{\{ field_hidden\('stats_use_sample'\) \}\}", stats_template)


def test_server_language_precedes_stale_local_storage(monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    with app.test_client() as client:
        html = client.get("/stats?lang=en").get_data(as_text=True)
    assert 'name="datalab-language" content="en"' in html
    rendered = Scripts()
    rendered.feed(html)
    language_script = next("".join(code) for code in rendered.inline if "function splitDualText" in "".join(code))
    source = (ROOT / "app_web/static/js/i18n.js").read_text()
    _node(
        "const vm=require('node:vm'),fs=require('node:fs');\n"
        f"const source={source!r}; let ready;\n"
        "const toggle={value:'',addEventListener(){}};"
        "const context={window:{},document:{readyState:'loading',documentElement:{},"
        "querySelector(){return {content:'en'}},querySelectorAll(){return []},"
        "getElementById(id){return id==='lang-toggle'?toggle:null},"
        "addEventListener(name,fn){ready=fn},body:{}},"
        "localStorage:{getItem(){return 'zh'},setItem(){}},console}; vm.createContext(context);\n"
        "vm.runInContext(source,context); if(context.window.i18nModule.getLang()!=='en') throw Error('server language ignored');"
        f"vm.runInContext({language_script!r},context);"
        "if(toggle.value!=='en'||!context.document.cookie.startsWith('datalab_lang=en;')) throw Error('toggle/cookie language diverged');"
    )


def test_stats_workflow_switch_hides_and_shows_its_hints(monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    with app.test_client() as client:
        html = client.get("/stats").get_data(as_text=True)
    rendered = Scripts()
    rendered.feed(html)
    inline = next("".join(code) for code in rendered.inline if "syncAdvancedWorkflowFields" in "".join(code))
    _node(
        "const fs=require('node:fs'),vm=require('node:vm');\n"
        f"const source={inline!r};\n"
        "const listeners={}; const controls=['stats_mode','stats_use_sample','stats_trim_fraction',"
        "'stats_use_weighted_variance','stats_value_columns','stats_group_column','stats_sigma_column',"
        "'stats_bootstrap_target','stats_bootstrap_confidence','stats_bootstrap_resamples','stats_bootstrap_seed',"
        "'stats_hypothesis_test','stats_hypothesis_b_column','stats_hypothesis_null','stats_hypothesis_alternative',"
        "'stats_hypothesis_alpha','stats_hypothesis_expected_source','stats_hypothesis_fitted_parameters',"
        "'stats_time_series_method','stats_time_series_time_column','stats_time_series_window_size',"
        "'stats_time_series_min_periods','stats_time_series_alignment','stats_time_series_denominator',"
        "'stats_time_series_ewma_parameter','stats_time_series_ewma_value','stats_time_series_adjust',"
        "'stats_matrix_missing_policy'].map(id=>({id,value:id==='stats_workflow'?'standard':id==='stats_bootstrap_target'?'mean':'mean',"
        "hidden:false,style:{},addEventListener(name,fn){listeners[id+':'+name]=fn;},closest(){return null;}}));\n"
        "const workflow={value:'standard',addEventListener(name,fn){listeners.workflow=fn;}};\n"
        "const hints=[{dataset:{statsWorkflowField:'stats_value_columns'},hidden:true},"
        "{dataset:{statsWorkflowField:'stats_use_sample'},hidden:true}];\n"
        "const byId=id=>id==='stats_workflow'?workflow:id==='stats_mode'?controls[0]:"
        "id==='stats_bootstrap_target'?controls[7]:id==='stats_weighted_options'||id==='stats_descriptive_options'?{style:{}}:null;\n"
        "const document={addEventListener(name,fn){listeners.ready=fn;},getElementById:byId,"
        "querySelector(){return null;},querySelectorAll(selector){return selector==='input, select'?controls:selector==='[data-stats-workflow-field]'?hints:[];}};\n"
        "const context={document,window:{},console,URL,Blob,Uint8Array,atob}; vm.createContext(context);"
        "vm.runInContext(source,context); listeners.ready();\n"
        "if(!hints[0].hidden||hints[1].hidden) throw Error('standard hint visibility mismatch');\n"
        "workflow.value='hypothesis_tests'; listeners.workflow();\n"
        "if(hints[0].hidden||!hints[1].hidden) throw Error('hypothesis hint visibility mismatch');\n"
        "workflow.value='grouped_statistics'; listeners.workflow();\n"
        "if(hints[0].hidden||hints[1].hidden) throw Error('grouped hints should be visible');\n"
    )


def test_stats_advanced_result_renders_bilingual_workflow_name(monkeypatch):
    monkeypatch.setenv("DATALAB_DEBUG", "1")
    app = create_app()
    with app.test_client() as client:
        client.get("/stats")
        with client.session_transaction() as session:
            csrf = session["csrf_token"]
        response = client.post("/stats", data={
            "stats_data_text": "A B\n1 2\n2 4\n3 6",
            "stats_workflow": "hypothesis_tests",
            "stats_hypothesis_test": "welch_t",
            "stats_value_columns": "A",
            "stats_hypothesis_b_column": "B",
        }, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-dual-text="假设检验 / Hypothesis tests"' in html
    assert "hypothesis_tests</h2>" not in html


def test_spreadsheet_load_restores_minimum_columns():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},document:{},Event:function(){}}; vm.createContext(context);
vm.runInContext(fs.readFileSync('app_web/static/js/spreadsheet.js','utf8'),context);
const sheet=Object.create(context.window.DataLabSpreadsheet.prototype);
Object.assign(sheet,{minRows:1,minCols:3,fixedHeaders:null,_headers:[],_rows:[],
 _clearNotice(){},_render(){},_showNotice(){}});
assert.equal(sheet.loadFromText('A\n1'),true);
assert.deepEqual(Array.from(sheet._headers),['A','B','C']);
assert.deepEqual(Array.from(sheet._rows[0]),['1','','']);
''')


def test_csv_escapes_headers():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},document:{}}; vm.createContext(context);
vm.runInContext(fs.readFileSync('app_web/static/js/number_format.js','utf8'),context);
const headers=['comma,header','say "hello"','line\nbreak'].map(textContent=>({textContent}));
const table={querySelectorAll(selector){return selector==='thead th'?headers:selector==='tbody tr'?[]:[];}};
assert.equal(context.window.DLNumberFormat.tableToCsv(table,false,10,false),
 '"comma,header","say ""hello""","line\nbreak"');
''')


def test_stream_and_collaboration_replacement_lifecycle_and_accepted_disconnect():
    stream = (ROOT / "app_web/static/js/stream-submit.js").read_text()
    collab_ui = (ROOT / "app_web/static/js/collab-ui.js").read_text()
    assert "DATALAB_PAGE_TEARDOWN" in stream and "DATALAB_PAGE_TEARDOWN" in collab_ui
    assert "stream.connectionLost" in stream
    assert 'data-i18n="stream.resubmit"' in (ROOT / "app_web/templates/base.html").read_text()
    assert "event.detail.code === 'patch_too_large' ? 'tooLarge'" in collab_ui
    assert "event.detail.code === 'unauthorized_or_state_too_large' ? 'stateError'" in collab_ui


def test_stream_falls_back_before_acceptance_but_prompts_after_acceptance():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const listeners={}, intervals=new Set(); let opened=0, submitted=0;
const socketHandlers={}; let disconnected=false;
const socket={connected:true,on(k,fn){socketHandlers[k]=fn;},emit(){},disconnect(){disconnected=true;}};
function element(id){return {id,hidden:true,textContent:'',dataset:{},setAttribute(k,v){this[k]=v;},onclick:null};}
const ids=Object.fromEntries(['stream-progress','stream-stage','stream-elapsed','stream-cancel','stream-resubmit'].map(id=>[id,element(id)]));
const window={location:{search:''},i18nModule:{t:key=>key},DATALAB_PAGE_TEARDOWN:[],
 io:()=>socket,dispatchEvent(){},
 addEventListener(k,fn){(listeners[k]??=[]).push(fn);},clearInterval(id){intervals.delete(id);},
 setInterval(fn){const id={fn};intervals.add(id);return id;}};
const document={getElementById:id=>ids[id],querySelector:()=>null,createElement:()=>({remove(){}}),
 open(){opened++;},write(){},close(){}};
const context={window,document,URLSearchParams,Date,setTimeout,clearTimeout,FormData:function(){},AbortController,
 CustomEvent:function(type,options){this.type=type;this.detail=options.detail;},
 ReadableStream:function(){},TextDecoder,fetch:null,HTMLFormElement:{prototype:{submit(){submitted++;}}}};
vm.createContext(context);vm.runInContext(fs.readFileSync('app_web/static/js/collab.js','utf8'),context);
vm.runInContext(fs.readFileSync('app_web/static/js/stream-submit.js','utf8'),context);
const form={dataset:{streamEndpoint:'/run'},requestSubmit(){submitted++;},submit(){submitted++;},appendChild(){}};
function response(frames){let i=0;return {status:200,body:{getReader(){return {async read(){return i<frames.length?{done:false,value:new TextEncoder().encode(frames[i++])}:{done:true};},async cancel(){},releaseLock(){}};}}};}
(async()=>{
 context.fetch=async()=>{throw Error('offline');};
 await window.DATALAB_STREAM.start(form,null,()=>{}); assert.equal(submitted,1);
 submitted=0; ids['stream-progress'].hidden=true; ids['stream-resubmit'].hidden=true;
 context.fetch=async()=>response(['event: queued\ndata: {}\n\n']);
 await window.DATALAB_STREAM.start(form,null,()=>{});
 assert.equal(submitted,0); assert.equal(ids['stream-progress'].hidden,false);
 assert.equal(ids['stream-stage'].textContent,'stream.connectionLost');
 assert.equal(ids['stream-resubmit'].hidden,false); ids['stream-resubmit'].onclick(); assert.equal(submitted,1);
 submitted=0; ids['stream-progress'].hidden=true;
 context.fetch=async()=>response(['event: error\ndata: {"code":"internal"}\n\n']);
 await window.DATALAB_STREAM.start(form,null,()=>{}); assert.equal(submitted,1);
 submitted=0; opened=0; ids['stream-progress'].hidden=true;
 const joining=window.DATALAB_COLLAB.joinSession('session','token','alice');
 socketHandlers.connect();
 socketHandlers.session_state({session_id:'session',version:1,participants:['alice'],shared_state:{}});
 await joining;
 context.fetch=async()=>response(['event: queued\ndata: {}\n\nevent: result\ndata: {"html":"<html>"}\n\n']);
 await window.DATALAB_STREAM.start(form,null,()=>{});
 assert(disconnected); assert.equal(intervals.size,0);
 assert.equal(opened,1); assert.equal(window.DATALAB_PAGE_TEARDOWN.length,0);
})();
''')
