"""Review regressions using production transport/UI/sheet and the L5b DOM model."""
from test_fd_l5b_spreadsheet_js import _PRELUDE
from test_fd_l8c_frontend import node


HARNESS = _PRELUDE.replace("fs.readFileSync(scriptPath, 'utf8')", "fs.readFileSync('app_web/static/js/spreadsheet.js', 'utf8')") + r'''
const assert = require('node:assert/strict');
sandbox.Event = FakeEvent;
sandbox.CustomEvent = class extends FakeEvent { constructor(type, options) { super(type, options); } };
sandbox.TextEncoder = TextEncoder; sandbox.URL = URL;
document.getElementById = id => document.querySelector('#' + id);
FakeElement.prototype.replaceChildren = function() { this.innerHTML = ''; };
const main = document.createElement('main'), form = document.createElement('form');
document.body.appendChild(main); main.appendChild(form);
const s = makeSheet({initialData:'A B C\n1 2 3\n4 5 6', minRows:1, minCols:1});
form.appendChild(s.host);
document.body.dataset.collabPage = 'fit';
const outside = document.createElement('button'); document.body.appendChild(outside);
const uiDialog = document.createElement('section'); uiDialog.id = 'collab-dialog'; uiDialog.hidden = true;
document.body.appendChild(uiDialog);
for (const id of ['name','link','status','participants','create','join','leave','copy','open','close']) {
  const el = document.createElement(['name','link'].includes(id) ? 'input' : 'button');
  el.id = 'collab-' + id; uiDialog.appendChild(el);
}
const globalTarget = document.createElement('div');
sandbox.addEventListener = globalTarget.addEventListener.bind(globalTarget);
sandbox.dispatchEvent = globalTarget.dispatchEvent.bind(globalTarget);
sandbox.location = {hash:'',href:'https://lab.example/fit',pathname:'/fit',search:''};
let timers = new Map(), timerId = 0;
sandbox.setTimeout = (fn, delay) => { timers.set(++timerId, {fn,delay}); return timerId; };
sandbox.clearTimeout = id => timers.delete(id);
function tick(delay) {
  const due = [...timers.entries()].filter(([id,t])=>t.delay<=delay);
  for (const [id,t] of due) { if(timers.delete(id)) t.fn(); }
}
const handlers = {}, sent = [];
const socket = {id:'alice', connected:true, on(k,fn){handlers[k]=fn;},
 emit(k,p,ack){sent.push({name:k,...p}); if(ack)ack();}, disconnect(){}};
sandbox.io = () => socket;
vm.runInContext(fs.readFileSync('app_web/static/js/collab.js','utf8'), sandbox);
// The selector model supports descendants, not child combinators.
const queryAllDocument = document.querySelectorAll.bind(document);
document.querySelectorAll = selector => queryAllDocument(selector.replaceAll(' > ', ' '));
vm.runInContext(fs.readFileSync('app_web/static/js/collab-ui.js','utf8'), sandbox);
const api = sandbox.DATALAB_COLLAB, ui = sandbox.DATALAB_COLLAB_UI;
function patch(value) { return {fit:{data_text:value}}; }
function remote(value, version, sender='bob', sequence=1) {
  handlers.state_update({version,patch:patch(value)});
  if (sender === 'alice') handlers.state_ack({version,client_sequence:sequence});
}
async function start() {
  const joined = api.joinSession('room','token','alice', value => {
    // Exercise the actual UI receiver registered through the normal entry flow below instead.
    ui.applyPatch('fit', [s.sheet._hiddenEl], value);
  });
  handlers.connect();
  handlers.session_state({session_id:'room',version:0,participants:['alice'],shared_state:patch(s.sheet._hiddenEl.value)});
  await joined;
}
async function enterUI() {
  document.getElementById('collab-name').value='alice';
  api.createSession=async()=>({session_id:'room',join_token:'token'});
  click(document.getElementById('collab-create'));
  await new Promise(setImmediate);
  handlers.connect();
  handlers.session_state({session_id:'room',version:0,participants:['alice'],shared_state:patch(s.sheet._hiddenEl.value)});
  await new Promise(setImmediate);
}
'''


def test_transport_interleaving_discards_stale_versions_and_preserves_inflight_edits():
    node(HARNESS + r'''
(async()=>{
 await start();
 s.sheet._hiddenEl.value='A'; api.sendStateUpdate(patch('A'));
 // Bob's B was accepted after Alice's A. Deliver highest version first.
 remote('B',2);
 remote('A',1,'alice');
 assert.equal(s.sheet._hiddenEl.value,'B','last server-accepted state must win');
 remote('stale',1); remote('duplicate',2);
 assert.equal(s.sheet._hiddenEl.value,'B','old/duplicate versions must be ignored');
 s.sheet._hiddenEl.value='C'; api.sendStateUpdate(patch('C'));
 s.sheet._hiddenEl.value='D'; api.sendStateUpdate(patch('D'));
 remote('C',3,'alice',2);
 assert.equal(s.sheet._hiddenEl.value,'D','older own echo must not erase later in-flight edit');
 remote('D',4,'alice',3);
 assert.equal(s.sheet._hiddenEl.value,'D');
})();
''')


def test_own_echo_preserves_unsent_input_until_debounce():
    node(HARNESS + r'''
(async()=>{
 await enterUI();
 const hidden=s.sheet._hiddenEl;
 hidden.value='A'; hidden.dispatchEvent(new FakeEvent('input')); tick(300);
 hidden.value='newer'; hidden.dispatchEvent(new FakeEvent('input'));
 remote('A',1,'alice');
 assert.equal(hidden.value,'newer','own echo must preserve unsent input');
 tick(300);
 assert.equal(sent.filter(e=>e.name==='state_update').at(-1).patch.fit.data_text,'newer');
 remote('newer',2,'alice',2);
 assert.equal(hidden.value,'newer');
})();
''')


def test_rejected_sheet_patch_keeps_hidden_and_visible_values_atomic():
    node(HARNESS + r'''
const before=s.sheet.serialize(), hidden=s.sheet._hiddenEl.value;
const changed=ui.applyPatch('fit',[s.sheet._hiddenEl],patch(Array(51).fill('x').join('\t')));
assert.equal(s.sheet.serialize(),before);
assert.equal(s.sheet._hiddenEl.value,hidden,'rejected sheet load must preserve submission value');
assert.equal(changed.length,0);
assert(notice(s.host));
''')


def test_text_view_input_bubbles_to_collaboration_and_debounces():
    node(HARNESS + r'''
(async()=>{
 await enterUI();
 s.sheet._openModal(); tick(100); s.sheet._toggleView();
 assert.equal(s.sheet._modalEl.parentNode,document.body);
 let changes=0; main.addEventListener('input',()=>changes++);
 s.sheet._textViewEl.value='A B\n7 8';
 s.sheet._textViewEl.dispatchEvent(new FakeEvent('input'));
 s.sheet._textViewEl.value='A B\n9 10';
 s.sheet._textViewEl.dispatchEvent(new FakeEvent('input'));
 assert.equal(changes,2,'hidden field must notify main from body-mounted text editor');
 assert.equal(sent.filter(e=>e.name==='state_update').length,0);
 tick(300);
 const updates=sent.filter(e=>e.name==='state_update');
 assert.equal(updates.length,1); assert.equal(updates[0].patch.fit.data_text,'A B\n9 10');
})();
''')


def test_invalid_text_view_draft_is_not_published_then_valid_text_syncs():
    node(HARNESS + r'''
(async()=>{
 await enterUI();
 s.sheet._openModal(); tick(100); s.sheet._toggleView();
 tick(300); sent.length=0;
 const text=s.sheet._textViewEl, before=s.sheet._hiddenEl.value;
 text.value=Array(51).fill('x').join('\t');
 text.dispatchEvent(new FakeEvent('input'));
 tick(300);
 assert.equal(sent.filter(e=>e.name==='state_update').length,0,
   'loadFromText-rejected spreadsheet drafts must remain local');
 assert.equal(s.sheet._hiddenEl.value,before,'invalid draft must not change accepted hidden value');
 assert(s.sheet._modalContent.querySelector('.spreadsheet-notice'),
   'the existing spreadsheet paste-limit notice should be shown');
 text.value='A B\n7 8'; text.dispatchEvent(new FakeEvent('input')); tick(300);
 assert.equal(sent.filter(e=>e.name==='state_update').at(-1).patch.fit.data_text,'A B\n7 8');
})();
''')


def test_remote_sheet_patch_restores_cell_focus_and_clamps_without_stealing():
    node(HARNESS + r'''
s.sheet._openModal(); tick(100);
const hidden=s.sheet._hiddenEl;
cellAt(1,2).focus();
ui.applyPatch('fit',[hidden],patch('A B C\n11 22 33\n44 55 66'));
assert(document.activeElement===cellAt(1,2),'remote render must restore active cell');
assert.equal(cellAt(1,2).getAttribute('tabindex'),'0');
ui.applyPatch('fit',[hidden],patch('A\n7'));
assert(document.activeElement===cellAt(0,0),'removed position must clamp to valid cell');
outside.focus(); ui.applyPatch('fit',[hidden],patch('A\n8'));
assert(document.activeElement===outside,'remote update must not steal outside focus');
s.sheet._closeModal(); outside.focus(); ui.applyPatch('fit',[hidden],patch('A\n9'));
assert(document.activeElement===outside,'closed editor must not steal focus');
''')


def test_rejected_submission_does_not_block_later_remote_updates():
    node(HARNESS + r'''
(async()=>{
 await start();
 s.sheet._hiddenEl.value='rejected'; api.sendStateUpdate(patch('rejected'));
 handlers.error({code:'unauthorized_or_state_too_large',client_sequence:1});
 assert.equal(s.sheet._hiddenEl.value,'A\tB\tC\n1\t2\t3\n4\t5\t6','rejection restores last accepted state');
 remote('accepted from bob',1);
 assert.equal(s.sheet._hiddenEl.value,'accepted from bob','rejection must release pending submission');
})();
''')


def test_reconnect_sends_unsent_input_after_snapshot():
    node(HARNESS + r'''
(async()=>{
 await enterUI();
 const hidden=s.sheet._hiddenEl;
 hidden.value='offline pending'; hidden.dispatchEvent(new FakeEvent('input'));
 handlers.disconnect(); handlers.connect();
 handlers.session_state({session_id:'room',version:0,participants:['alice'],shared_state:patch('server')});
 tick(300);
 assert.equal(sent.filter(e=>e.name==='state_update').at(-1)?.patch.fit.data_text,'offline pending');
})();
''')


def test_real_grid_input_is_protected_during_spreadsheet_debounce():
    node(HARNESS + r'''
(async()=>{
 await enterUI(); s.sheet._openModal(); tick(100); tick(300);
 remote(s.sheet._hiddenEl.value,1,'alice',1);
 const cell=cellAt(0,0); cell.textContent='new-local';
 cell.dispatchEvent(new FakeEvent('input'));
 remote('A B C\nold-peer 2 3',2);
 assert.equal(cellAt(0,0).textContent,'new-local','remote update must preserve pending grid edit');
 tick(150); tick(300);
 assert(sent.filter(e=>e.name==='state_update').at(-1).patch.fit.data_text.includes('new-local'));
})();
''')


def test_remote_sheet_patch_restores_selection_and_clamps_offsets():
    node(HARNESS + r'''
// Extend the L5b model with the text-node Range operations used by browsers.
Object.defineProperty(FakeElement.prototype,'firstChild',{get(){
 if(this.children.length) return this.children[0];
 if(!this._text) return null;
 return this._textNode ??= {nodeType:3,parentNode:this};
}});
class TextRange {
 selectNodeContents(el){this.root=el;this.startContainer=el;this.startOffset=0;this.endContainer=el;this.endOffset=el.textContent.length;}
 setStart(node,offset){this.startContainer=node;this.startOffset=offset;}
 setEnd(node,offset){this.endContainer=node;this.endOffset=offset;}
 toString(){return this.root.textContent.slice(this.startOffset,this.endOffset);}
}
document.createRange=()=>new TextRange();
let selected;
const selection={get rangeCount(){return selected?1:0;},getRangeAt:()=>selected,removeAllRanges(){selected=null;},addRange(range){selected=range;}};
sandbox.getSelection=()=>selection;
s.sheet._openModal(); tick(100);
ui.applyPatch('fit',[s.sheet._hiddenEl],patch('A\nabcdef'));
const cell=cellAt(0,0);cell.focus();
selected={startContainer:cell.firstChild,startOffset:2,endContainer:cell.firstChild,endOffset:5};
ui.applyPatch('fit',[s.sheet._hiddenEl],patch('A\nxyz'));
assert(document.activeElement===cellAt(0,0));
assert(selected.startContainer===cellAt(0,0).firstChild);
assert(selected.endContainer===cellAt(0,0).firstChild);
assert.equal(selected.startOffset,2); assert.equal(selected.endOffset,3);
ui.applyPatch('fit',[s.sheet._hiddenEl],patch('A\n'));
assert(document.activeElement===cellAt(0,0));
assert.equal(selected.startOffset,0); assert.equal(selected.endOffset,0);
''')


def test_ack_waits_for_its_version_before_releasing_buffered_state():
    node(HARNESS + r'''
(async()=>{
 await start();
 s.sheet._hiddenEl.value='local'; api.sendStateUpdate(patch('local'));
 remote('older peer',1);
 handlers.state_ack({client_sequence:1,version:2});
 assert.equal(s.sheet._hiddenEl.value,'local','ack must wait for corresponding state version');
 remote('accepted',2);
 assert.equal(s.sheet._hiddenEl.value,'accepted');
})();
''')
