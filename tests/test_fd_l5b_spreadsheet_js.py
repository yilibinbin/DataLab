"""L5b-1/2/3 — spreadsheet editor dialog: focus lifecycle, paste limits, clear confirm.

``app_web/static/js/spreadsheet.js`` runs unmodified in node inside a ``vm``
context backed by a small fake DOM (elements, a descendant/attribute selector
engine, bubbling events, focus/activeElement, a one-text-node Selection/Range
model, ``window.confirm``). Each test sends real key/click/paste events and
checks where focus goes and what data the component holds.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPREADSHEET_JS = ROOT / "app_web" / "static" / "js" / "spreadsheet.js"
I18N_JS = ROOT / "app_web" / "static" / "js" / "i18n.js"
NODE = shutil.which("node")

needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

_PRELUDE = r"""
const fs = require('fs');
const vm = require('vm');
const scriptPath = process.argv[process.argv.length - 1];

class FakeEvent {
  constructor(type, init) {
    Object.assign(this, { bubbles: true, key: '', shiftKey: false, altKey: false,
      ctrlKey: false, metaKey: false, isComposing: false }, init || {});
    this.type = type;
    this.defaultPrevented = false;
    this._stopped = false;
  }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this._stopped = true; }
}

function dispatch(target, evt) {
  evt.target = target;
  for (let node = target; node; node = node.parentNode) {
    evt.currentTarget = node;
    for (const fn of (node._listeners[evt.type] || []).slice()) fn.call(node, evt);
    if (evt._stopped || !evt.bubbles) break;
  }
  return !evt.defaultPrevented;
}

function parseCompound(text) {
  const m = /^([a-zA-Z][\w-]*)?((?:\.[\w-]+|#[\w-]+|\[[^\]]+\])*)$/.exec(text);
  if (!m) throw new Error('fake DOM: unsupported selector ' + text);
  const parts = { tag: m[1] ? m[1].toUpperCase() : null, classes: [], id: null, attrs: [] };
  for (const token of m[2].match(/\.[\w-]+|#[\w-]+|\[[^\]]+\]/g) || []) {
    if (token[0] === '.') parts.classes.push(token.slice(1));
    else if (token[0] === '#') parts.id = token.slice(1);
    else {
      const a = /^\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]$/.exec(token);
      parts.attrs.push({ name: a[1], value: a[2] === undefined ? null : a[2] });
    }
  }
  return parts;
}

function matchCompound(el, p) {
  if (el.nodeType !== 1) return false;
  if (p.tag && el.tagName !== p.tag) return false;
  if (p.id && el.id !== p.id) return false;
  if (!p.classes.every((c) => el.classList.contains(c))) return false;
  return p.attrs.every((a) => a.value === null ? el.hasAttribute(a.name) : el.getAttribute(a.name) === a.value);
}

function matchesComplex(el, selector) {
  const compounds = selector.trim().split(/\s+/).map(parseCompound);
  if (!matchCompound(el, compounds[compounds.length - 1])) return false;
  let i = compounds.length - 2;
  for (let node = el.parentNode; i >= 0 && node && node.nodeType === 1; node = node.parentNode) {
    if (matchCompound(node, compounds[i])) i--;
  }
  return i < 0;
}

function matches(el, selectorList) {
  return selectorList.split(',').some((s) => matchesComplex(el, s));
}

// Browsers return a NodeList from querySelectorAll: indexable and iterable, with
// forEach/item, but without Array methods such as filter/map/pop.
class FakeNodeList {
  constructor(items) {
    items.forEach((item, i) => { this[i] = item; });
    Object.defineProperty(this, 'length', { value: items.length });
  }
  item(i) { return i >= 0 && i < this.length ? this[i] : null; }
  forEach(fn, thisArg) { for (let i = 0; i < this.length; i++) fn.call(thisArg, this[i], i, this); }
  *[Symbol.iterator]() { for (let i = 0; i < this.length; i++) yield this[i]; }
}
function queryAll(root, selectorList) {
  const out = [];
  (function walk(node) {
    for (const child of node.childNodes) {
      if (matches(child, selectorList)) out.push(child);
      walk(child);
    }
  })(root);
  return out;
}

const FOCUSABLE_TAGS = ['BUTTON', 'TEXTAREA', 'INPUT', 'SELECT'];

class FakeElement {
  constructor(tag, doc) {
    this.tagName = tag.toUpperCase();
    this.nodeType = 1;
    this.ownerDocument = doc;
    this.className = '';
    this.attributes = {};
    this.childNodes = [];
    this.parentNode = null;
    this.style = {};
    this.dataset = {};
    this.disabled = false;
    this.value = '';
    this._text = '';
    this._listeners = {};
    const el = this;
    this.classList = {
      add(...names) { for (const n of names) if (!el._classes().includes(n)) el.className = (el.className + ' ' + n).trim(); },
      remove(...names) { el.className = el._classes().filter((c) => !names.includes(c)).join(' '); },
      contains(name) { return el._classes().includes(name); },
    };
  }
  _classes() { return this.className.split(/\s+/).filter(Boolean); }
  get id() { return this.getAttribute('id') || ''; }
  set id(v) { this.setAttribute('id', v); }
  get contentEditable() { return this.getAttribute('contenteditable') || 'inherit'; }
  set contentEditable(v) { this.setAttribute('contenteditable', String(v)); }
  get children() { return this.childNodes; }
  get rows() { return this.tagName === 'TEXTAREA' ? this._rowsValue : this.childNodes.filter((n) => n.tagName === 'TR'); }
  set rows(v) { this._rowsValue = v; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  get nextElementSibling() {
    const p = this.parentNode;
    return p && p.childNodes ? p.childNodes[p.childNodes.indexOf(this) + 1] || null : null;
  }
  get nextSibling() { return this.nextElementSibling; }
  get isConnected() { return this.ownerDocument.contains(this); }
  get textContent() { return this.childNodes.length ? this.childNodes.map((c) => c.textContent).join('') : this._text; }
  set textContent(v) {
    for (const c of this.childNodes) c.parentNode = null;
    this.childNodes = [];
    this._text = String(v);
  }
  set innerHTML(v) {
    if (v !== '' && v !== '&times;') throw new Error('fake DOM: unsupported innerHTML fixture');
    this.textContent = v === '&times;' ? '×' : '';
  }
  setAttribute(n, v) { this.attributes[n] = String(v); }
  getAttribute(n) { return Object.prototype.hasOwnProperty.call(this.attributes, n) ? this.attributes[n] : null; }
  hasAttribute(n) { return Object.prototype.hasOwnProperty.call(this.attributes, n); }
  removeAttribute(n) { delete this.attributes[n]; }
  appendChild(c) { return this.insertBefore(c, null); }
  insertBefore(c, ref) {
    if (this._text) throw new Error('fake DOM: mixing text and element children is unsupported');
    if (c.parentNode) c.parentNode.removeChild(c);
    c.parentNode = this;
    const i = ref ? this.childNodes.indexOf(ref) : -1;
    if (i < 0) this.childNodes.push(c); else this.childNodes.splice(i, 0, c);
    return c;
  }
  removeChild(c) {
    const i = this.childNodes.indexOf(c);
    if (i >= 0) this.childNodes.splice(i, 1);
    c.parentNode = null;
    return c;
  }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(t, fn) { (this._listeners[t] = this._listeners[t] || []).push(fn); }
  removeEventListener(t, fn) {
    const l = this._listeners[t] || [];
    const i = l.indexOf(fn);
    if (i >= 0) l.splice(i, 1);
  }
  dispatchEvent(evt) { return dispatch(this, evt); }
  _rendered() {
    for (let x = this; x && x.nodeType === 1; x = x.parentNode) if (x.style.display === 'none') return false;
    return this.ownerDocument.contains(this);
  }
  _focusable() {
    if (FOCUSABLE_TAGS.includes(this.tagName)) return !this.disabled;
    return this.hasAttribute('tabindex') || this.getAttribute('contenteditable') === 'true';
  }
  focus() {
    const doc = this.ownerDocument;
    if (!this._rendered() || !this._focusable() || doc._active === this) return;
    doc._active = this;
    dispatch(this, new FakeEvent('focus', { bubbles: false }));
  }
  matches(sel) { return matches(this, sel); }
  querySelectorAll(sel) { return new FakeNodeList(queryAll(this, sel)); }
  querySelector(sel) { return queryAll(this, sel)[0] || null; }
}

class FakeRange {
  selectNodeContents(node) { this.node = node; this.start = 0; this.end = node.textContent.length; }
  setStart(container, offset) { if (container === this.node) this.start = offset; else this.start = this.end; }
  setEnd(container, offset) { if (container === this.node) this.end = offset; else this.end = this.start; }
  toString() { return this.node.textContent.slice(this.start, Math.max(this.start, this.end)); }
}

class FakeDocument {
  constructor() {
    this.nodeType = 9;
    this.parentNode = null;
    this._listeners = {};
    this._active = null;
    this.documentElement = new FakeElement('html', this);
    this.documentElement.parentNode = this;
    this.body = new FakeElement('body', this);
    this.documentElement.appendChild(this.body);
  }
  get activeElement() { return this._active && this._active._rendered() ? this._active : this.body; }
  createElement(tag) { return new FakeElement(tag, this); }
  createRange() { return new FakeRange(); }
  contains(n) { for (let x = n; x; x = x.parentNode) if (x === this) return true; return false; }
  addEventListener(t, fn) { (this._listeners[t] = this._listeners[t] || []).push(fn); }
  removeEventListener(t, fn) {
    const l = this._listeners[t] || [];
    const i = l.indexOf(fn);
    if (i >= 0) l.splice(i, 1);
  }
  querySelectorAll(sel) { return new FakeNodeList(queryAll(this.documentElement, sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

const document = new FakeDocument();
const confirmCalls = [];
let confirmAnswer = true;
let caret = null;
const sandbox = {
  document,
  console,
  JSON,
  setTimeout: (fn) => { fn(); return 0; },
  clearTimeout: () => {},
  confirm: (message) => { confirmCalls.push(message); return confirmAnswer; },
  getSelection: () => caret
    ? { rangeCount: 1, isCollapsed: true,
        getRangeAt: () => ({ startContainer: caret.node, startOffset: caret.offset,
                             endContainer: caret.node, endOffset: caret.offset }) }
    : { rangeCount: 0, isCollapsed: true },
  i18nModule: {
    t(key, params) { return 'T:' + key + (params ? ' ' + JSON.stringify(params) : ''); },
    applyI18n(root) {
      const scope = root || document.body;
      for (const el of [scope, ...scope.querySelectorAll('[data-i18n], [data-i18n-aria]')]) {
        const key = el.getAttribute('data-i18n');
        if (key) el.textContent = this.t(key, JSON.parse(el.getAttribute('data-i18n-params') || 'null') || undefined);
        const aria = el.getAttribute('data-i18n-aria');
        if (aria) el.setAttribute('aria-label', this.t(aria));
      }
    },
  },
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), sandbox);
const Sheet = sandbox.DataLabSpreadsheet;

function key(target, k, opts) {
  const e = new FakeEvent('keydown', Object.assign({ key: k }, opts || {}));
  target.dispatchEvent(e);
  return e;
}
function click(target) {
  const e = new FakeEvent('click');
  target.dispatchEvent(e);
  return e;
}
function paste(target, text) {
  const e = new FakeEvent('paste', { clipboardData: { getData: () => text } });
  target.dispatchEvent(e);
  return e;
}
function label(el) {
  if (!el) return null;
  if (el.tagName === 'TD' || el.tagName === 'TH') {
    return 'cell(' + (el.dataset.row === undefined ? -1 : Number(el.dataset.row)) + ',' + Number(el.dataset.col) + ')';
  }
  return el.getAttribute('data-i18n') || el.className.split(' ')[0] || el.tagName;
}
function makeSheet(opts) {
  const host = document.createElement('div');
  document.body.appendChild(host);
  const sheet = new Sheet(host, opts || {});
  return { host, sheet, preview: host.querySelector('.spreadsheet-preview') };
}
function openWithKeyboard(s) {
  s.preview.focus();
  key(s.preview, 'Enter');
  return document.activeElement;
}
function dialog() { return Array.from(document.querySelectorAll('[role="dialog"]')).pop(); }
function overlayOpen() { return dialog().parentNode.classList.contains('open'); }
function cellAt(row, col) {
  const d = dialog();
  const section = row < 0 ? d.querySelector('thead') : d.querySelector('tbody');
  const tr = section.rows[row < 0 ? 0 : row];
  return tr ? tr.children[col + 1] || null : null;
}
function byI18n(k) { return dialog().querySelector('[data-i18n="' + k + '"]'); }
function tabbableCells() {
  return Array.from(dialog().querySelectorAll('[contenteditable="true"]')).filter((c) => c.getAttribute('tabindex') !== '-1');
}
function notice(root) {
  const n = (root || dialog()).querySelector('.spreadsheet-notice');
  return n && n.style.display !== 'none' && n.textContent
    ? { role: n.getAttribute('role'), i18n: n.getAttribute('data-i18n'), text: n.textContent }
    : null;
}
const SAMPLE = 'A B C\n1 2 3\n4 5 6';
"""


def _run(body: str):
    assert SPREADSHEET_JS.is_file()
    script = _PRELUDE + "\nconst __result = (() => {\n" + body + "\n})();\nprocess.stdout.write(JSON.stringify(__result));\n"
    completed = subprocess.run(
        [NODE, "-e", script, "--", str(SPREADSHEET_JS)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def _i18n_block(lang: str) -> str:
    text = I18N_JS.read_text(encoding="utf-8")
    zh_start = text.index("    zh: {")
    en_start = text.index("    en: {")
    return text[zh_start:en_start] if lang == "zh" else text[en_start : text.index("  };", en_start)]


# --------------------------------------------------------------------------
# Static checks
# --------------------------------------------------------------------------


@needs_node
def test_spreadsheet_js_parses():
    completed = subprocess.run([NODE, "--check", str(SPREADSHEET_JS)], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr


def test_spreadsheet_i18n_keys_exist_in_both_languages():
    keys = set(re.findall(r"'(spreadsheet\.[A-Za-z]+)'", SPREADSHEET_JS.read_text(encoding="utf-8")))
    assert {
        "spreadsheet.closeEditor",
        "spreadsheet.textViewLabel",
        "spreadsheet.clearConfirm",
        "spreadsheet.pasteTooLarge",
        "spreadsheet.pasteTooManyRows",
        "spreadsheet.pasteTooManyColumns",
        "spreadsheet.pasteTooManyCells",
    } <= keys
    missing = [f"{lang}:{k}" for k in sorted(keys) for lang in ("zh", "en") if f"'{k}':" not in _i18n_block(lang)]
    assert missing == []


# --------------------------------------------------------------------------
# L5b-1 · P1-10 — real dialog semantics and focus lifecycle
# --------------------------------------------------------------------------


@needs_node
@pytest.mark.parametrize(
    ("current", "total", "shift", "expected"),
    [
        (0, 5, False, 1),
        (3, 5, False, 4),
        (4, 5, False, 0),   # wrap forward
        (0, 5, True, 4),    # wrap backward
        (2, 5, True, 1),
        (-1, 5, False, 0),  # focus outside the dialog → first
        (-1, 5, True, 4),   # … or last when going backwards
        (0, 1, False, 0),
        (0, 1, True, 0),
        (-1, 0, False, -1), # nothing focusable
    ],
)
def test_next_focus_index(current, total, shift, expected):
    result = _run(f"return Sheet.nextFocusIndex({current}, {total}, {json.dumps(shift)});")
    assert result == expected


@needs_node
@pytest.mark.parametrize(
    ("row", "col", "key", "header", "expected"),
    [
        (0, 0, "ArrowDown", True, [1, 0]),
        (0, 0, "Enter", True, [1, 0]),
        (1, 2, "ArrowUp", True, [0, 2]),
        (0, 1, "ArrowUp", True, [-1, 1]),   # into the editable header row
        (0, 1, "ArrowUp", False, None),     # fixed headers are not cells
        (-1, 1, "ArrowUp", True, None),
        (-1, 1, "ArrowDown", True, [0, 1]),
        (0, 0, "ArrowLeft", True, None),
        (0, 2, "ArrowRight", True, None),   # no wrap at the row end
        (0, 1, "ArrowRight", True, [0, 2]),
        (0, 1, "ArrowLeft", True, [0, 0]),
        (3, 0, "ArrowDown", True, None),    # last row
        (3, 0, "Enter", True, None),
        (1, 1, "Tab", True, None),          # Tab is the dialog's, not the grid's
        (1, 1, "a", True, None),
    ],
)
def test_cell_navigation_target(row, col, key, header, expected):
    result = _run(f"return Sheet.cellNavigationTarget({row}, {col}, {json.dumps(key)}, 4, 3, {json.dumps(header)});")
    assert (None if result is None else [result["row"], result["col"]]) == expected


@needs_node
def test_dialog_has_modal_semantics_and_accessible_names():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const d = dialog();
        const title = document.querySelector('#' + d.getAttribute('aria-labelledby'));
        const close = d.querySelector('.spreadsheet-modal-close');
        const text = d.querySelector('.spreadsheet-text-view');
        return {
          role: d.getAttribute('role'),
          modal: d.getAttribute('aria-modal'),
          title: title && title.textContent,
          titleInside: !!title && d.contains(title),
          closeName: close.getAttribute('aria-label'),
          closeKey: close.getAttribute('data-i18n-aria'),
          textName: text.getAttribute('aria-label'),
          textKey: text.getAttribute('data-i18n-aria'),
        };
        """
    )
    assert result == {
        "role": "dialog",
        "modal": "true",
        "title": "T:spreadsheet.editData",
        "titleInside": True,
        "closeName": "T:spreadsheet.closeEditor",
        "closeKey": "spreadsheet.closeEditor",
        "textName": "T:spreadsheet.textViewLabel",
        "textKey": "spreadsheet.textViewLabel",
    }


@needs_node
def test_open_focuses_a_cell_and_escape_returns_focus_to_the_opener():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        const first = label(openWithKeyboard(s));
        const esc = key(document.activeElement, 'Escape');
        return { first, prevented: esc.defaultPrevented, open: overlayOpen(),
                 focus: document.activeElement === s.preview };
        """
    )
    assert result == {"first": "cell(0,0)", "prevented": True, "open": False, "focus": True}


@needs_node
@pytest.mark.parametrize("closer", ["escape-on-toolbar", "escape-on-dialog", "done", "close", "backdrop"])
def test_every_way_of_closing_restores_focus(closer):
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const d = dialog();
        const closer = %s;
        if (closer === 'escape-on-toolbar') { byI18n('spreadsheet.addRow').focus(); key(document.activeElement, 'Escape'); }
        if (closer === 'escape-on-dialog') { d.focus(); key(document.activeElement, 'Escape'); }
        if (closer === 'done') click(byI18n('spreadsheet.done'));
        if (closer === 'close') click(d.querySelector('.spreadsheet-modal-close'));
        if (closer === 'backdrop') click(d.parentNode);
        return { open: overlayOpen(), focus: document.activeElement === s.preview };
        """
        % json.dumps(closer)
    )
    assert result == {"open": False, "focus": True}


@needs_node
def test_focus_returns_to_a_non_preview_opener():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        const opener = document.createElement('button');
        document.body.appendChild(opener);
        opener.focus();
        s.sheet._openModal();
        key(document.activeElement, 'Escape');
        return document.activeElement === opener;
        """
    )
    assert result is True


_TAB_WALK = """
const order = [];
const prevented = [];
for (let i = 0; i < %d; i++) {
  const e = key(document.activeElement, 'Tab', { shiftKey: %s });
  prevented.push(e.defaultPrevented);
  order.push(label(document.activeElement));
}
return { order, prevented };
"""


@needs_node
def test_tab_cycles_forward_through_every_dialog_control():
    result = _run(
        "const s = makeSheet({ initialData: SAMPLE }); openWithKeyboard(s);\n" + _TAB_WALK % (7, "false")
    )
    assert result["order"] == [
        "spreadsheet.done",
        "spreadsheet-modal-close",
        "spreadsheet.addCol",
        "spreadsheet.addRow",
        "spreadsheet.clear",
        "spreadsheet.textView",
        "cell(0,0)",
    ]
    assert all(result["prevented"])


@needs_node
def test_shift_tab_cycles_backward_through_every_dialog_control():
    result = _run(
        "const s = makeSheet({ initialData: SAMPLE }); openWithKeyboard(s);\n" + _TAB_WALK % (7, "true")
    )
    assert result["order"] == [
        "spreadsheet.textView",
        "spreadsheet.clear",
        "spreadsheet.addRow",
        "spreadsheet.addCol",
        "spreadsheet-modal-close",
        "spreadsheet.done",
        "cell(0,0)",
    ]
    assert all(result["prevented"])


@needs_node
def test_tab_skips_hidden_controls_and_includes_the_text_view():
    fixed = _run(
        "const s = makeSheet({ initialData: 'ALPHA 1', fixedHeaders: ['Name', 'Value'] });"
        " openWithKeyboard(s);\n" + _TAB_WALK % (6, "false")
    )
    assert fixed["order"] == [
        "spreadsheet.done",
        "spreadsheet-modal-close",
        "spreadsheet.addRow",
        "spreadsheet.clear",
        "spreadsheet.textView",
        "cell(0,0)",
    ]
    text_view = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        click(byI18n('spreadsheet.textView'));
        dialog().querySelector('.spreadsheet-text-view').focus();
        """
        + _TAB_WALK % (7, "false")
    )
    assert text_view["order"] == [
        "spreadsheet.done",
        "spreadsheet-modal-close",
        "spreadsheet.addCol",
        "spreadsheet.addRow",
        "spreadsheet.clear",
        "spreadsheet.tableView",
        "spreadsheet-text-view",
    ]


@needs_node
def test_tab_from_outside_the_dialog_is_pulled_back_in():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const stray = document.createElement('button');
        document.body.appendChild(stray);
        stray.focus();
        const e = key(stray, 'Tab');
        return { prevented: e.defaultPrevented, focus: label(document.activeElement) };
        """
    )
    assert result == {"prevented": True, "focus": "spreadsheet-modal-close"}


@needs_node
def test_arrow_keys_and_enter_move_between_cells_with_a_single_tab_stop():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const steps = [];
        function step(k, opts, caretOffset) {
          const cell = document.activeElement;
          caret = caretOffset === undefined ? null : { node: cell, offset: caretOffset };
          const e = key(cell, k, opts);
          steps.push([k + (opts && opts.shiftKey ? '+shift' : ''), label(document.activeElement), e.defaultPrevented]);
        }
        step('ArrowDown');                    // (0,0) -> (1,0)
        step('ArrowUp');                      // (1,0) -> (0,0)
        step('ArrowUp');                      // (0,0) -> header (-1,0)
        step('Enter');                        // header -> (0,0)
        step('ArrowRight', {}, 0);            // caret before '1': stays, default caret move
        step('ArrowRight', {}, 1);            // caret at end: -> (0,1)
        step('ArrowRight', { shiftKey: true }, 1);  // extending a selection: stays
        step('ArrowLeft', {}, 0);             // caret at start: -> (0,0)
        step('ArrowLeft', {}, 0);             // first column: stays
        const tabbable = tabbableCells().map(label);
        return { steps, tabbable, active: label(document.activeElement) };
        """
    )
    assert result["steps"] == [
        ["ArrowDown", "cell(1,0)", True],
        ["ArrowUp", "cell(0,0)", True],
        ["ArrowUp", "cell(-1,0)", True],
        ["Enter", "cell(0,0)", True],
        ["ArrowRight", "cell(0,0)", False],
        ["ArrowRight", "cell(0,1)", True],
        ["ArrowRight+shift", "cell(0,1)", False],
        ["ArrowLeft", "cell(0,0)", True],
        ["ArrowLeft", "cell(0,0)", False],
    ]
    assert result["tabbable"] == ["cell(0,0)"]


@needs_node
def test_tab_returns_to_the_last_active_cell():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        key(document.activeElement, 'ArrowDown');
        key(document.activeElement, 'ArrowDown');
        key(document.activeElement, 'Tab');   // -> Done
        key(document.activeElement, 'Tab', { shiftKey: true });
        return label(document.activeElement);
        """
    )
    assert result == "cell(2,0)"


@needs_node
def test_focus_stays_in_the_grid_after_a_paste_rerenders_it():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        key(document.activeElement, 'ArrowDown');
        const e = paste(document.activeElement, 'X Y\\n7 8\\n9 10');
        const active = document.activeElement;
        return { prevented: e.defaultPrevented, focus: label(active), inDialog: dialog().contains(active),
                 data: s.sheet.serialize() };
        """
    )
    assert result == {
        "prevented": True,
        "focus": "cell(1,0)",
        "inDialog": True,
        "data": "X\tY\n7\t8\n9\t10",
    }


# --------------------------------------------------------------------------
# L5b-2 · DOS-WEB-PASTE — size limits before parsing/rendering
# --------------------------------------------------------------------------

_LIMITS = "{ maxChars: 10, maxRows: 3, maxCols: 2, maxCells: 4 }"


@needs_node
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("abcdefghij", None),                      # 10 chars = limit
        ("abcdefghijk", ["chars", 10, 11]),
        ("a\nb\nc", None),                         # 3 rows = limit
        ("a\nb\nc\nd", ["rows", 3, 4]),
        ("a\n\n b\n\nc", None),                    # blank lines are not rows
        ("a b", None),                             # 2 cols = limit
        ("a b c", ["cols", 2, 3]),
        ("a,b", None),
        ("a,b,c", ["cols", 2, 3]),
        ("a b\nc d", None),                        # 4 cells = limit
        ("a b\nc d\ne", ["cells", 4, 6]),
        ("", None),
    ],
)
def test_check_paste_limits_boundaries(text, expected):
    result = _run(f"return Sheet.checkPasteLimits({json.dumps(text)}, {_LIMITS});")
    assert (None if result is None else [result["reason"], result["limit"], result["actual"]]) == expected


@needs_node
def test_default_limits_do_not_exceed_the_server_text_limits():
    from app_web import security

    limits = _run("return Sheet.PASTE_LIMITS;")
    assert limits["maxChars"] <= security.MAX_TEXT_INPUT_LENGTH
    assert limits["maxRows"] <= security.MAX_TEXT_LINES
    assert limits == {"maxChars": 1_000_000, "maxRows": 10_000, "maxCols": 50, "maxCells": 100_000}


@needs_node
@pytest.mark.parametrize(
    ("paste_js", "reason_key"),
    [
        ("'x'.repeat(1000001)", "spreadsheet.pasteTooLarge"),
        ("'1\\n'.repeat(10001)", "spreadsheet.pasteTooManyRows"),
        ("Array(51).fill('1').join(',')", "spreadsheet.pasteTooManyColumns"),
        ("Array(2001).fill(Array(50).fill('1').join(',')).join('\\n')", "spreadsheet.pasteTooManyCells"),
    ],
)
def test_oversized_paste_is_blocked_with_a_visible_notice(paste_js, reason_key):
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const before = s.sheet.serialize();
        const cells = dialog().querySelectorAll('tbody td').length;
        const e = paste(document.activeElement, %s);
        return { prevented: e.defaultPrevented, unchanged: s.sheet.serialize() === before,
                 cells: dialog().querySelectorAll('tbody td').length === cells, notice: notice() };
        """
        % paste_js
    )
    assert result["prevented"] is True
    assert result["unchanged"] is True
    assert result["cells"] is True
    assert result["notice"]["role"] == "alert"
    assert result["notice"]["i18n"] == reason_key
    assert result["notice"]["text"].startswith("T:" + reason_key)


@needs_node
def test_paste_at_the_column_limit_is_accepted_and_clears_the_notice():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        paste(document.activeElement, Array(51).fill('1').join(','));
        const rejected = notice();
        paste(document.activeElement, Array(50).fill('7').join(','));
        return { rejected: !!rejected, notice: notice(), cols: s.sheet.serialize().split('\\n')[0].split('\\t').length };
        """
    )
    assert result == {"rejected": True, "notice": None, "cols": 50}


@needs_node
def test_single_row_paste_offset_cannot_exceed_the_column_limit():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const before = s.sheet.serialize();
        key(document.activeElement, 'ArrowRight', {});   // caret null -> treated as edge
        const e = paste(document.activeElement, Array(50).fill('1').join(','));   // starts at column 1
        return { focus: label(document.activeElement), prevented: e.defaultPrevented,
                 unchanged: s.sheet.serialize() === before, notice: notice() && notice().i18n };
        """
    )
    assert result == {
        "focus": "cell(0,1)",
        "prevented": True,
        "unchanged": True,
        "notice": "spreadsheet.pasteTooManyColumns",
    }


@needs_node
def test_load_from_text_rejects_oversized_text_without_rendering():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        const before = s.sheet.serialize();
        const ok = s.sheet.loadFromText('1\\n'.repeat(10001));
        return { ok, unchanged: s.sheet.serialize() === before, notice: notice(s.host) };
        """
    )
    assert result["ok"] is False
    assert result["unchanged"] is True
    assert result["notice"]["i18n"] == "spreadsheet.pasteTooManyRows"


@needs_node
def test_oversized_text_view_stays_open_for_correction():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        click(byI18n('spreadsheet.textView'));
        const area = dialog().querySelector('.spreadsheet-text-view');
        area.value = '1\\n'.repeat(10001);
        area.dispatchEvent(new FakeEvent('input'));
        click(byI18n('spreadsheet.tableView'));           // try to switch back to the table
        const stillText = area.style.display !== 'none';
        area.focus();
        key(area, 'Escape');                               // try to close
        const stillOpen = overlayOpen();
        const blocked = notice() && notice().i18n;
        area.value = 'P Q\\n1 2';
        area.dispatchEvent(new FakeEvent('input'));
        key(area, 'Escape');
        return { stillText, stillOpen, blocked, open: overlayOpen(), data: s.sheet.serialize(),
                 focus: document.activeElement === s.preview };
        """
    )
    assert result == {
        "stillText": True,
        "stillOpen": True,
        "blocked": "spreadsheet.pasteTooManyRows",
        "open": False,
        "data": "P\tQ\n1\t2",
        "focus": True,
    }


# --------------------------------------------------------------------------
# L5b-3 — clearing asks for confirmation
# --------------------------------------------------------------------------


@needs_node
def test_clear_keeps_the_data_when_confirmation_is_declined():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        const before = s.sheet.serialize();
        confirmAnswer = false;
        const button = byI18n('spreadsheet.clear');
        button.focus();
        click(button);
        return { calls: confirmCalls.slice(), unchanged: s.sheet.serialize() === before,
                 focus: document.activeElement === button, open: overlayOpen() };
        """
    )
    assert result == {"calls": ["T:spreadsheet.clearConfirm"], "unchanged": True, "focus": True, "open": True}


@needs_node
def test_clear_empties_the_table_after_confirmation():
    result = _run(
        """
        const s = makeSheet({ initialData: SAMPLE });
        openWithKeyboard(s);
        confirmAnswer = true;
        click(byI18n('spreadsheet.clear'));
        return { calls: confirmCalls.length, data: s.sheet.serialize() };
        """
    )
    assert result == {"calls": 1, "data": "A\tB\tC"}


@needs_node
def test_clearing_an_empty_table_does_not_ask():
    result = _run(
        """
        const s = makeSheet({});
        openWithKeyboard(s);
        click(byI18n('spreadsheet.clear'));
        return { calls: confirmCalls.length, data: s.sheet.serialize() };
        """
    )
    assert result == {"calls": 0, "data": "A\tB\tC"}
