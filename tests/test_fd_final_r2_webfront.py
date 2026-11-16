"""Round-two final Web front regressions."""
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def _node(script: str) -> None:
    node = shutil.which("node") or "/opt/homebrew/bin/node"
    result = subprocess.run([node, "-e", script], cwd=ROOT, capture_output=True,
                            text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_queued_error_does_not_fallback_to_duplicate_submission():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class El { constructor(){this.dataset={};this.hidden=false;this.textContent='';this.onclick=null;}
 setAttribute(k,v){this.attrs??={};this.attrs[k]=v;} }
const form=new El();form.dataset.streamEndpoint='/api/run/stats';let nativeSubmits=0;form.requestSubmit=()=>nativeSubmits++;
const panel=new El(),stage=new El(),elapsed=new El(),cancel=new El(),resubmit=new El();
const document={getElementById:id=>({'stream-progress':panel,'stream-stage':stage,'stream-elapsed':elapsed,'stream-cancel':cancel,'stream-resubmit':resubmit})[id],
 querySelector:()=>null,createElement:()=>new El()};
const window={location:{search:''},setInterval:()=>1,clearInterval(){},i18nModule:{t:key=>key}};
const frame='event: queued\ndata: {}\n\nevent: error\ndata: {"message":"failed"}\n\n';
const response={status:200,body:{getReader:()=>({read:async()=>({done:false,value:new TextEncoder().encode(frame)}),cancel:async()=>{},releaseLock(){}})}};
const context={window,document,TextDecoder,TextEncoder,AbortController,ReadableStream,URLSearchParams,FormData:class{},
 fetch:async()=>response,HTMLFormElement:{prototype:{submit(){nativeSubmits++;}}}};
vm.createContext(context);vm.runInContext(fs.readFileSync('app_web/static/js/stream-submit.js','utf8'),context);
const restore=()=>{};context.window.DATALAB_STREAM.start(form,null,restore);
setTimeout(()=>{
 assert.equal(nativeSubmits,0,'accepted computation must not be submitted a second time');
 assert.equal(panel.hidden,false);assert.equal(stage.textContent,'stream.connectionLost');
 assert.equal(resubmit.hidden,false);assert.equal(typeof resubmit.onclick,'function');
},0);
''')


def test_collaboration_rejoins_after_bfcache_restore_and_syncs_edits():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let context, sent=[], joins=0, observed=0, disconnected=0;
class Target {
 constructor(id){this.id=id;this.listeners={};this.disabled=false;this.hidden=false;this.tabIndex=0;this.value='';this.children=[];this.classList={contains:()=>false};}
 addEventListener(k,fn){(this.listeners[k]??=[]).push(fn);} removeEventListener(k,fn){this.listeners[k]=(this.listeners[k]||[]).filter(x=>x!==fn);}
 dispatchEvent(e){for(const fn of [...(this.listeners[e.type]||[])])fn(e);return true;} focus(){context.document.activeElement=this;}
 replaceChildren(){this.children=[];} appendChild(el){this.children.push(el);} click(){this.dispatchEvent({type:'click'});}
 querySelectorAll(){return [];} }
const keys=['dialog','name','link','status','participants','create','join','leave','copy','open','close'];
const ids=Object.fromEntries(keys.map(k=>['collab-'+k,new Target(k)]));ids['collab-dialog'].hidden=true;
ids['dynamic-params-container']=new Target('params');
const main=new Target('main'), data=Object.assign(new Target('data'),{name:'data_text',type:'hidden',tagName:'INPUT',value:'start'});
main.querySelectorAll=()=>[data]; ids['collab-dialog'].querySelectorAll=()=>[];
const win=new Target('window');win.location={hash:'#collab=room.token',href:'https://lab.example/fit#collab=room.token',pathname:'/fit',search:''};
win.history={replaceState(){}};win.i18nModule={t:key=>key};
win.DATALAB_COLLAB={
 createSession:async()=>({session_id:'room',join_token:'token'}),
 joinSession:async(id,token,name,receive)=>{joins++;win.receive=receive;win.dispatchEvent({type:'collab:session_state',detail:{session_id:id,participants:[name],shared_state:{fit:{data_text:'joined'}}}});},
 sendStateUpdate:patch=>sent.push(patch),leaveSession:()=>{disconnected++;return Promise.resolve();},teardown:()=>{disconnected++;}
};
context={window:win,document:{readyState:'complete',body:{dataset:{collabPage:'fit'}},activeElement:ids['collab-open'],getElementById:id=>ids[id],querySelector:()=>main,querySelectorAll:()=>[main],createElement:()=>new Target('li')},
 navigator:{clipboard:{writeText:async()=>{}}},TextEncoder,URL,Event:function(type){this.type=type;},MutationObserver:class{constructor(cb){this.cb=cb;}observe(){observed++;}disconnect(){observed--; }},
 setTimeout,clearTimeout,fetch:async()=>({ok:true,json:async()=>({participants:['alice']})})};
vm.createContext(context);vm.runInContext(fs.readFileSync('app_web/static/js/collab-ui.js','utf8'),context);
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 ids['collab-name'].value='alice';ids['collab-join'].click();await wait(0);assert.equal(joins,1);assert.equal(observed,1);
 data.value='draft before cache';main.dispatchEvent({type:'input',target:data});
 win.dispatchEvent({type:'pagehide',persisted:true});assert.equal(observed,0);
 win.dispatchEvent({type:'pageshow',persisted:true});await wait(0);assert.equal(joins,2,'bfcache restore must reconnect the prior session');assert.equal(observed,1);
 assert.equal(data.value,'draft before cache','reconnect must preserve an unsent local draft');
 data.value='after restore';main.dispatchEvent({type:'input',target:data});await wait(350);
 assert.equal(sent.length,1);assert.equal(sent[0].fit.data_text,'after restore');
 const teardown=win.DATALAB_PAGE_TEARDOWN[0];teardown();assert.equal(observed,0);
 assert.equal((win.listeners['collab:session_state']||[]).length,0,'document replacement path removes listeners permanently');
})().catch(error=>{console.error(error);process.exitCode=1;});
''')


def test_language_switch_updates_url_lang_and_preserves_query():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let replaced;
const window={location:{search:'?lang=en&view=full',href:'https://lab.example/stats?lang=en&view=full',pathname:'/stats'},history:{replaceState:(state,title,url)=>replaced=url}};
const context={window,document:{readyState:'loading',documentElement:{},addEventListener(){},querySelector:()=>null},localStorage:{setItem(){},getItem(){return null;}},URL};
vm.createContext(context);vm.runInContext(fs.readFileSync('app_web/static/js/i18n.js','utf8'),context);
context.window.i18nModule.setLang('zh');
assert.equal(replaced,'/stats?lang=zh&view=full');
''')


def test_modal_spreadsheet_load_expands_to_widest_data_row():
    _node(r'''
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},document:{},Event:function(){}};vm.createContext(context);
vm.runInContext(fs.readFileSync('app_web/static/js/spreadsheet.js','utf8'),context);
const sheet=Object.create(context.window.DataLabSpreadsheet.prototype);
Object.assign(sheet,{minRows:1,minCols:2,fixedHeaders:null,_headers:[],_rows:[],_modalEl:{classList:{contains:()=>true}},
 _clearNotice(){},_showNotice(){},_render(){this.grid={headers:this._headers.slice(),rows:this._rows.map(row=>row.slice())};}});
assert.equal(sheet.loadFromText('x,y\n1,2,3'),true);
assert.equal(JSON.stringify(sheet.grid.headers),JSON.stringify(['x','y','C']));
assert.equal(JSON.stringify(sheet.grid.rows[0]),JSON.stringify(['1','2','3']));
assert.equal(sheet.serialize(),'x\ty\tC\n1\t2\t3');
''')
