"""Rendered controls and dependency-free Node behavior checks."""
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess

import pytest

from app_web.server import create_app_with_socketio

ROOT = Path(__file__).resolve().parents[1]


class Elements(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("path", ["/", "/error", "/fit", "/stats", "/roots"])
def test_rendered_controls_and_csp(monkeypatch, enabled, path):
    monkeypatch.setenv("DATALAB_WEB_SECRET", "l8c-secret")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1" if enabled else "0")
    app, _ = create_app_with_socketio()
    response = app.test_client().get(path, base_url="https://lab.example:8443")
    assert response.status_code == 200
    tags = Elements(response.text).tags
    ids = {attrs.get("id"): attrs for _, attrs in tags if "id" in attrs}
    scripts = [attrs.get("src") for tag, attrs in tags if tag == "script"]
    for script in ["vendor/socket.io.min.js", "js/collab.js", "js/collab-ui.js"]:
        assert ("/static/" + script in scripts) is enabled
    assert ("collab-open" in ids) is enabled
    csp = response.headers["Content-Security-Policy"]
    for origin in ["ws://lab.example:8443", "wss://lab.example:8443"]:
        assert (origin in csp) is enabled
    if enabled:
        assert ids["collab-dialog"]["role"] == "dialog"
        assert ids["collab-dialog"]["aria-modal"] == "true"
        assert ids["collab-dialog"]["aria-labelledby"] == "collab-title"
        assert ids["collab-status"]["aria-live"] == "polite"
        start = response.text.index('id="collab-dialog"')
        assert response.text.index('id="collab-status"') > response.text.index("</section>", start)
        assert any(t == "label" and a.get("for") == "collab-name" for t, a in tags)
        assert any(t == "label" and a.get("for") == "collab-link" for t, a in tags)


def test_vendor_integrity_and_license():
    data = (ROOT / "app_web/static/vendor/socket.io.min.js").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "d5d79a35039e860b32bdef4795528b05c2f788d4b2d9dacc913120e2878f7b3f"
    assert b"Released under the MIT License" in data[:1000]
    assert "MIT" in (ROOT / "app_web/static/vendor/socket.io.LICENSE").read_text()


def node(script):
    executable = shutil.which("node")
    if not executable:
        pytest.skip("node unavailable")
    completed = subprocess.run([executable, "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr


def test_fragment_patch_and_debounce():
    node(r'''
const assert = require('node:assert/strict');
const fs = require('node:fs'), vm = require('node:vm');
const context = {window: {}, document: {readyState:'loading', addEventListener(){}}, TextEncoder, URL,
 setTimeout, clearTimeout};
vm.createContext(context);
vm.runInContext(fs.readFileSync('app_web/static/js/collab-ui.js', 'utf8'), context);
const u = context.window.DATALAB_COLLAB_UI;
const link = u.shareLink('https://lab.example/fit?lang=en#old','abc_-','token_-');
assert.equal(link, 'https://lab.example/fit?lang=en#collab=abc_-.token_-');
assert.equal(u.parseFragment('#collab=abc_-.token_-').session_id, 'abc_-');
for (const bad of ['#other=x', '#collab=a.', '#collab=a.b.c', '#collab=%3C.x']) assert.equal(u.parseFragment(bad), null);
function field(name,type,value){return {name,type,value,tagName:'INPUT',checked:false};}
const text = field('data_text','hidden','1 2');
const check = field('compile_pdf','checkbox','1'); check.checked = true;
const fields = [text, check, field('csrf_token','hidden','secret'),field('file','file','secret'),
 field('password','password','secret'), field('constructor','text','bad')];
const patch = u.buildPatch('extrapolation', fields);
assert.equal(JSON.stringify(patch), '{"extrapolation":{"data_text":"1 2","compile_pdf":true}}');
u.applyPatch('extrapolation', fields, {extrapolation:{data_text:'3 4',compile_pdf:false,csrf_token:'evil',file:'evil'}});
assert.equal(text.value,'3 4'); assert.equal(check.checked,false);
assert.equal(fields[2].value,'secret'); assert.equal(fields[3].value,'secret');
u.applyPatch('fit', fields, {extrapolation:{data_text:'wrong page'}}); assert.equal(text.value,'3 4');
assert.equal(u.patchFits({fit:{data_text:','.repeat(40000)}}),true);
assert.equal(u.patchFits({x:'a'.repeat(65536)}),false);
assert.equal(u.patchFits({x:'汉'.repeat(22000)}),false);
let count=0; const d=u.debounce(()=>count++,15); d();d();d();
setTimeout(()=>{assert.equal(count,1);d();d.cancel();setTimeout(()=>assert.equal(count,1),25);},30);
''')


def test_socket_client_events_csrf_and_leave():
    node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let handlers={},sent=[],events=[],disconnected=false;
const socket={connected:true,on(k,v){handlers[k]=v;},emit(k,v,ack){sent.push([k,v]);if(ack)ack();},disconnect(){disconnected=true;}};
const context={window:{io:()=>socket,dispatchEvent:e=>events.push(e)},CustomEvent:function(k,v){this.type=k;this.detail=v.detail;},
 document:{querySelector:()=>({content:'csrf-value'})},setTimeout,clearTimeout,TextEncoder,
 fetch:async(url,opts)=>{assert.equal(opts.headers['X-CSRF-Token'],'csrf-value');return {ok:true,json:async()=>({session_id:'abc',join_token:'token'})};}};
vm.createContext(context);vm.runInContext(fs.readFileSync('app_web/static/js/collab.js','utf8'),context);
(async()=>{
 const c=context.window.DATALAB_COLLAB;await c.createSession();
 let update;const joined=c.joinSession('abc','token','alice',p=>update=p);
 handlers.connect();assert.equal(sent[0][0],'join');
 handlers.session_state({session_id:'abc',version:0,participants:['alice'],shared_state:{}});await joined;
 for(const k of ['joined','left']) handlers[k]({session_id:'abc',participant:'bob'});
 handlers.state_update({version:1,patch:{fit:{x:'3'}}});assert.equal(update.fit.x,'3');
 c.sendStateUpdate({fit:{x:'4'}});
 handlers.state_update({version:2,patch:{fit:{x:'4'}}});
 handlers.state_ack({version:2,client_sequence:1});
 handlers.error({code:'patch_too_large'});
 for(const k of ['session_state','joined','left','state_update','error']) assert(events.some(e=>e.type==='collab:'+k));
 await c.leaveSession();assert.equal(sent.at(-1)[0],'leave');assert(disconnected);assert.equal(c.currentSessionId(),null);
 const pending=c.joinSession('abc','token','alice').catch(error=>error);
 await c.leaveSession();const error=await Promise.race([pending,new Promise((_,reject)=>setTimeout(()=>reject(new Error('pending join did not settle')),500))]);
 assert.equal(error.code,'cancelled');
})();
''')


def test_spreadsheet_data_field_bridge():
    node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},document:{readyState:'loading',addEventListener(){}},Event:function(name,opts){this.type=name;this.bubbles=opts.bubbles;},setTimeout,clearTimeout};
vm.createContext(context);
vm.runInContext(fs.readFileSync('app_web/static/js/spreadsheet.js','utf8'),context);
vm.runInContext(fs.readFileSync('app_web/static/js/collab-ui.js','utf8'),context);
let events=[],loaded;
const proto=context.window.DataLabSpreadsheet.prototype;
const hidden={name:'data_text',type:'textarea',tagName:'TEXTAREA',value:'',dispatchEvent:e=>events.push(e)};
const instance={serialize:()=> 'A\tB\n1\t2',_hiddenEl:hidden,_textViewEl:null,onSync:null};
proto._sync.call(instance);
assert.equal(hidden._datalabSpreadsheet,instance);
assert.equal(events[0].type,'input');assert.equal(events[0].bubbles,true);
instance.loadFromText=value=>loaded=value;
context.window.DATALAB_COLLAB_UI.applyPatch('fit',[hidden],{fit:{data_text:'A\tB\n3\t4'}});
assert.equal(loaded,'A\tB\n3\t4');
loaded=null;context.window.DATALAB_COLLAB_UI.applyPatch('fit',[hidden],{fit:{data_text:'A\tB\n3\t4'}});assert.equal(loaded,null);
''')


DIALOG_HARNESS = r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let context, sent=[], leaves=0, created=0, removed, onMutation;
class Target {
 constructor(id){this.id=id;this.listeners={};this.disabled=false;this.hidden=false;this.tabIndex=0;this.value='';this.children=[];}
 addEventListener(k,fn){(this.listeners[k]??=[]).push(fn);}
 dispatchEvent(e){for(const fn of this.listeners[e.type]||[])fn(e);return true;}
 focus(){context.document.activeElement=this;}
 replaceChildren(){this.children=[];}
 appendChild(el){this.children.push(el);}
 click(){this.dispatchEvent({type:'click'});}
}
const ids=Object.fromEntries(['dialog','name','link','status','participants','create','join','leave','copy','open','close'].map(k=>['collab-'+k,new Target(k)]));
ids['dynamic-params-container']=new Target('params');
const dialog=ids['collab-dialog'];dialog.hidden=true;
const background=new Target('main');
const data=Object.assign(new Target('data'),{name:'data_text',type:'hidden',tagName:'INPUT',value:'local'});
const checkbox=Object.assign(new Target('checkbox'),{name:'use_file',type:'checkbox',tagName:'INPUT',checked:false});
const csrf=Object.assign(new Target('csrf'),{name:'csrf_token',type:'hidden',tagName:'INPUT',value:'secret'});
const method=Object.assign(new Target('method'),{name:'method',tagName:'SELECT',value:'richardson'});
let dynamic=Object.assign(new Target('precision'),{name:'precision',tagName:'INPUT',type:'number',value:'10'});
const fields=[data,checkbox,csrf,method,dynamic];
method.addEventListener('change',()=>{
 dynamic=Object.assign(new Target('dynamic'),{name:method.value==='wynn'?'iterations':'precision',tagName:'INPUT',type:'number',value:'10'});
 fields[4]=dynamic;
});
background.querySelectorAll=()=>fields;
for(const f of fields)f.dispatchEvent=function(e){Target.prototype.dispatchEvent.call(this,e);background.dispatchEvent(e);return true;};
dialog.querySelectorAll=()=>[ids['collab-close'],ids['collab-name'],ids['collab-create'],ids['collab-join'],ids['collab-leave'],ids['collab-link'],ids['collab-copy']];
const window=new Target('window');window.location={hash:'#collab=abc.token',href:'https://lab.example/fit#collab=abc.token',pathname:'/fit',search:''};
window.history={replaceState:(state,title,url)=>removed=url};
window.i18nModule={t:key=>key};
window.DATALAB_COLLAB={
 createSession:async()=>{created++;return {session_id:'new',join_token:'secret'};},
 joinSession:async(id,token,name,receive)=>{
   window.receive=receive;
   window.dispatchEvent({type:'collab:session_state',detail:{session_id:id,participants:[name],shared_state:{fit:{data_text:'remote',use_file:true,csrf_token:'evil',method:'richardson',precision:'64'}}}});
 },
 sendStateUpdate:patch=>sent.push(patch),leaveSession:()=>{leaves++;return Promise.resolve();}
};
context={window,document:{readyState:'complete',body:{dataset:{collabPage:'fit'}},activeElement:ids['collab-open'],
 getElementById:id=>ids[id],querySelector:()=>background,querySelectorAll:()=>[background],createElement:()=>new Target('li')},
 navigator:{clipboard:{writeText:async()=>{}}},TextEncoder,URL,Event:function(type,opts){this.type=type;this.bubbles=opts?.bubbles;},
 MutationObserver:class {constructor(callback){onMutation=callback;}observe(){}},
 setTimeout,clearTimeout,fetch:async()=>({ok:true,json:async()=>({participants:['alice']})})};
vm.createContext(context);vm.runInContext(fs.readFileSync('app_web/static/js/collab-ui.js','utf8'),context);
const wait=ms=>new Promise(r=>setTimeout(r,ms));
'''


def test_dialog_invitation_sync_focus_and_leave():
    node(DIALOG_HARNESS + r'''
(async()=>{
 assert.equal(background.inert,true);assert.equal(removed,'/fit');assert.equal(dialog.hidden,false);assert.equal(context.document.activeElement,ids['collab-name']);
 ids['collab-join'].click();await wait(0);assert.equal(ids['collab-status'].textContent,'collab.nameRequired');
 ids['collab-name'].value='alice';ids['collab-join'].click();await wait(0);
 assert.equal(dynamic.value,'64');
 window.receive({fit:{method:'wynn',iterations:'7'}});assert.equal(dynamic.name,'iterations');assert.equal(dynamic.value,'7');
 assert.equal(data.value,'remote');assert.equal(checkbox.checked,true);assert.equal(csrf.value,'secret');assert.equal(sent.length,0);
 assert.equal(ids['collab-participants'].children[0].textContent,'alice');
 assert.equal(ids['collab-link'].value,'https://lab.example/fit#collab=abc.token');
 window.receive({fit:{data_text:'silent'}});await wait(350);assert.equal(sent.length,0);
 data.value='edit';background.dispatchEvent({type:'input'});background.dispatchEvent({type:'input'});await wait(350);
 assert.equal(sent.length,1);assert.equal(sent[0].fit.data_text,'edit');assert(!('csrf_token' in sent[0].fit));
 data.value='汉'.repeat(23000);background.dispatchEvent({type:'input'});await wait(350);assert.equal(sent.length,1);
 assert.equal(ids['collab-status'].textContent,'collab.tooLarge');
 ids['collab-copy'].focus();dialog.dispatchEvent({type:'keydown',key:'Tab',shiftKey:false,preventDefault(){}});
 assert.equal(context.document.activeElement,ids['collab-close']);
 ids['collab-close'].focus();dialog.dispatchEvent({type:'keydown',key:'Tab',shiftKey:true,preventDefault(){}});
 assert.equal(context.document.activeElement,ids['collab-copy']);
 dialog.dispatchEvent({type:'keydown',key:'Escape',preventDefault(){}});assert.equal(dialog.hidden,true);assert.equal(background.inert,false);assert.equal(context.document.activeElement,ids['collab-open']);
 let resolveOld;context.fetch=()=>new Promise(resolve=>resolveOld=resolve);
 window.dispatchEvent({type:'collab:joined',detail:{session_id:'abc',participant:'bob'}});
 data.value='cancel';background.dispatchEvent({type:'input'});ids['collab-leave'].click();await wait(350);
 assert.equal(leaves,1);assert.equal(sent.length,1);assert.equal(ids['collab-participants'].children.length,0);
 ids['collab-create'].click();await wait(0);assert.equal(created,1);assert.equal(ids['collab-link'].value,'https://lab.example/fit#collab=new.secret');
 resolveOld({ok:true,json:async()=>({participants:['old-room-bob']})});await wait(0);
 assert.equal(ids['collab-participants'].children[0].textContent,'alice');
 window.dispatchEvent({type:'pagehide'});assert.equal(leaves,2);assert.equal(ids['collab-create'].disabled,false);
})();
''')


def test_page_teardown_hook_cancels_collaboration_debounce():
    node(DIALOG_HARNESS + r'''
(async()=>{
 const pending=new Map(); let next=0;
 context.setTimeout=(callback,delay)=>{const id=++next;pending.set(id,{callback,delay});return id;};
 context.clearTimeout=id=>pending.delete(id);
 ids['collab-name'].value='alice';ids['collab-join'].click();await wait(0);
 data.value='edited';background.dispatchEvent({type:'input',target:data});
 assert([...pending.values()].some(timer=>timer.delay===300));
 const teardown=window.DATALAB_PAGE_TEARDOWN[0];assert.equal(typeof teardown,'function');teardown();
 assert.equal(pending.size,0);assert.equal(leaves,1);
 assert.equal(window.DATALAB_PAGE_TEARDOWN.length,0);
})();
''')


def test_csp_does_not_interpolate_host_directives(monkeypatch):
    monkeypatch.setenv("DATALAB_WEB_SECRET", "l8c-secret")
    monkeypatch.setenv("DATALAB_ENABLE_COLLAB", "1")
    app, _ = create_app_with_socketio()
    response = app.test_client().get("/", headers={"Host": "lab.example;connect-src *"})
    assert "connect-src *" not in response.headers.get("Content-Security-Policy", "")


@pytest.mark.parametrize("stage", ["create", "join"])
def test_pagehide_cancels_pending_entry(stage):
    node(DIALOG_HARNESS + f"const stage={stage!r};" + r'''
(async()=>{
 let complete, joins=0;
 ids['collab-name'].value='alice';
 if(stage==='create')window.DATALAB_COLLAB.createSession=()=>new Promise(resolve=>complete=resolve);
 window.DATALAB_COLLAB.joinSession=()=>{joins++;return new Promise(resolve=>complete=resolve);};
 ids['collab-'+stage].click();await wait(0);
 window.dispatchEvent({type:'pagehide'});
 assert.equal(ids['collab-create'].disabled,false);
 complete(stage==='create'?{session_id:'late',join_token:'secret'}:undefined);await wait(0);
 assert.equal(joins,stage==='create'?0:1);
 assert.equal(ids['collab-status'].textContent,'collab.disconnected');
})();
''')


def test_delayed_dynamic_fields_receive_snapshot_once():
    node(DIALOG_HARNESS + r'''
(async()=>{
 fields.pop();ids['collab-name'].value='alice';ids['collab-join'].click();await wait(0);
 data.value='local during load';background.dispatchEvent({type:'input',target:data});await wait(350);
 assert.equal(sent[0].fit.precision,'64');
 const late=Object.assign(new Target('late'),{name:'precision',tagName:'INPUT',type:'number',value:'10'});
 fields.push(late);assert.equal(typeof onMutation,'function');onMutation();assert.equal(late.value,'64');
 late.value='70';onMutation();assert.equal(late.value,'70');
})();
''')
