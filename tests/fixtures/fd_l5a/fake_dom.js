'use strict';
/*
 * Minimal fake DOM + page-script runner for lane-L5a node tests.
 *
 * DataLab Web has no browser automation and no npm dependencies, so this file
 * implements just the DOM subset its scripts use: an element/text tree with
 * attributes, dataset, classList, inline style, simple CSS selectors (tag, #id,
 * .class, [attr], [attr=v|*=|^=|$=|~=], descendant and ">" combinators, comma
 * lists), event dispatch with bubbling, focus tracking and select/option
 * values. Unsupported selectors throw so tests fail loudly instead of passing
 * vacuously. Scripts run inside a node `vm` context whose global is `window`.
 */

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ELEMENT_NODE = 1;
const TEXT_NODE = 3;
const DOCUMENT_NODE = 9;
const VOID_TAGS = new Set([
  'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr',
]);
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", times: '\u00d7', nbsp: '\u00a0' };

function decodeEntities(text) {
  return String(text).replace(/&(#x[0-9a-fA-F]+|#\d+|[a-zA-Z]+);/g, (match, body) => {
    if (body[0] === '#') {
      const code = body[1] === 'x' || body[1] === 'X' ? parseInt(body.slice(2), 16) : parseInt(body.slice(1), 10);
      return Number.isFinite(code) ? String.fromCodePoint(code) : match;
    }
    return Object.prototype.hasOwnProperty.call(ENTITIES, body) ? ENTITIES[body] : match;
  });
}

function camelToKebab(name) {
  return String(name).replace(/[A-Z]/g, (ch) => '-' + ch.toLowerCase());
}

function kebabToCamel(name) {
  return String(name).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
}

class FakeEvent {
  constructor(type, init) {
    const opts = init || {};
    this.type = String(type);
    this.bubbles = Boolean(opts.bubbles);
    this.cancelable = Boolean(opts.cancelable);
    this.key = opts.key;
    this.shiftKey = Boolean(opts.shiftKey);
    this.detail = opts.detail;
    this.target = null;
    this.currentTarget = null;
    this.defaultPrevented = false;
    this.propagationStopped = false;
    this.immediateStopped = false;
  }

  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this.propagationStopped = true; }
  stopImmediatePropagation() { this.propagationStopped = true; this.immediateStopped = true; }
}

class FakeEventTarget {
  constructor(errorSink) {
    this._listeners = new Map();
    this._errorSink = errorSink;
  }

  addEventListener(type, fn, options) {
    if (typeof fn !== 'function') return;
    const once = typeof options === 'object' && options !== null && Boolean(options.once);
    const list = this._listeners.get(type) || [];
    if (list.some((entry) => entry.fn === fn)) return;
    list.push({ fn, once });
    this._listeners.set(type, list);
  }

  removeEventListener(type, fn) {
    const list = this._listeners.get(type);
    if (list) this._listeners.set(type, list.filter((entry) => entry.fn !== fn));
  }

  _invoke(evt) {
    evt.currentTarget = this;
    const handlers = [];
    const inline = this['on' + evt.type];
    if (typeof inline === 'function') handlers.push({ fn: inline, once: false });
    handlers.push(...(this._listeners.get(evt.type) || []));
    for (const entry of handlers) {
      if (entry.once) this.removeEventListener(evt.type, entry.fn);
      try {
        const result = entry.fn.call(this, evt);
        if (result && typeof result.then === 'function') {
          result.then(undefined, (err) => this._errorSink(err));
        }
      } catch (err) {
        // Browsers report listener exceptions but keep dispatching.
        this._errorSink(err);
      }
      if (evt.immediateStopped) break;
    }
  }
}

class FakeNode extends FakeEventTarget {
  constructor(doc, nodeType, errorSink) {
    super(errorSink || (doc && doc._errorSink));
    this.ownerDocument = doc;
    this.nodeType = nodeType;
    this.parentNode = null;
    this.childNodes = [];
  }

  get parentElement() {
    const parent = this.parentNode;
    return parent && parent.nodeType === ELEMENT_NODE ? parent : null;
  }

  get nextSibling() {
    const parent = this.parentNode;
    if (!parent) return null;
    return parent.childNodes[parent.childNodes.indexOf(this) + 1] || null;
  }

  get previousSibling() {
    const parent = this.parentNode;
    if (!parent) return null;
    return parent.childNodes[parent.childNodes.indexOf(this) - 1] || null;
  }

  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get isConnected() { return Boolean(this.ownerDocument) && this.ownerDocument.contains(this); }

  appendChild(node) { return this.insertBefore(node, null); }

  insertBefore(node, ref) {
    if (!(node instanceof FakeNode)) throw new TypeError('insertBefore: not a node');
    if (node.contains(this)) throw new Error('insertBefore: hierarchy error');
    if (ref && ref.parentNode !== this) throw new Error('insertBefore: reference node is not a child');
    if (node.parentNode) node.parentNode.removeChild(node);
    node.parentNode = this;
    if (ref) this.childNodes.splice(this.childNodes.indexOf(ref), 0, node);
    else this.childNodes.push(node);
    return node;
  }

  removeChild(node) {
    const index = this.childNodes.indexOf(node);
    if (index < 0) throw new Error('removeChild: not a child');
    this.childNodes.splice(index, 1);
    node.parentNode = null;
    return node;
  }

  remove() {
    if (this.parentNode) this.parentNode.removeChild(this);
  }

  contains(node) {
    for (let cursor = node; cursor; cursor = cursor.parentNode) {
      if (cursor === this) return true;
    }
    return false;
  }

  get textContent() {
    return this.childNodes.map((child) => child.textContent).join('');
  }

  set textContent(value) {
    for (const child of this.childNodes) child.parentNode = null;
    this.childNodes = [];
    const text = value === null || value === undefined ? '' : String(value);
    if (text) this.appendChild(new FakeText(this.ownerDocument, text));
  }

  dispatchEvent(evt) {
    if (!evt.target) evt.target = this;
    const pathNodes = [];
    for (let cursor = this; cursor; cursor = cursor.parentNode) pathNodes.push(cursor);
    const doc = this.nodeType === DOCUMENT_NODE ? this : this.ownerDocument;
    if (doc && pathNodes[pathNodes.length - 1] === doc && doc._windowEvents) pathNodes.push(doc._windowEvents);
    for (const node of evt.bubbles ? pathNodes : [this]) {
      node._invoke(evt);
      if (evt.propagationStopped) break;
    }
    return !evt.defaultPrevented;
  }
}

class FakeText extends FakeNode {
  constructor(doc, text) {
    super(doc, TEXT_NODE);
    this.data = String(text);
  }

  get nodeValue() { return this.data; }
  set nodeValue(value) { this.data = String(value); }
  get textContent() { return this.data; }
  set textContent(value) { this.data = value === null || value === undefined ? '' : String(value); }
}

function createStyle(element) {
  const store = {};
  const api = {
    _parse(text) {
      for (const key of Object.keys(store)) delete store[key];
      String(text || '').split(';').forEach((decl) => {
        const index = decl.indexOf(':');
        if (index < 0) return;
        const prop = decl.slice(0, index).trim();
        const value = decl.slice(index + 1).trim();
        if (prop) store[kebabToCamel(prop)] = value;
      });
    },
    _clear() {
      for (const key of Object.keys(store)) delete store[key];
    },
  };
  return new Proxy(store, {
    get(target, prop) {
      if (prop in api) return api[prop];
      if (typeof prop !== 'string') return undefined;
      return Object.prototype.hasOwnProperty.call(target, prop) ? target[prop] : '';
    },
    set(target, prop, value) {
      target[prop] = value === null || value === undefined ? '' : String(value);
      return true;
    },
  });
}

function createDataset(element) {
  return new Proxy({}, {
    get(_, prop) {
      if (typeof prop !== 'string') return undefined;
      const value = element.getAttribute('data-' + camelToKebab(prop));
      return value === null ? undefined : value;
    },
    set(_, prop, value) {
      element.setAttribute('data-' + camelToKebab(prop), String(value));
      return true;
    },
    has(_, prop) {
      return typeof prop === 'string' && element.hasAttribute('data-' + camelToKebab(prop));
    },
    deleteProperty(_, prop) {
      element.removeAttribute('data-' + camelToKebab(prop));
      return true;
    },
  });
}

function createClassList(element) {
  const read = () => (element.getAttribute('class') || '').split(/\s+/).filter(Boolean);
  const write = (names) => element.setAttribute('class', names.join(' '));
  return {
    add(...names) { const current = read(); names.forEach((n) => { if (!current.includes(n)) current.push(n); }); write(current); },
    remove(...names) { write(read().filter((n) => !names.includes(n))); },
    contains(name) { return read().includes(name); },
    toggle(name, force) {
      const has = read().includes(name);
      const want = force === undefined ? !has : Boolean(force);
      if (want && !has) this.add(name);
      if (!want && has) this.remove(name);
      return want;
    },
    get length() { return read().length; },
  };
}

/* ------------------------------ selectors ------------------------------ */

function splitTopLevel(text, separator) {
  const parts = [];
  let depth = 0;
  let quote = null;
  let current = '';
  for (const ch of text) {
    if (quote) {
      if (ch === quote) quote = null;
      current += ch;
      continue;
    }
    if (ch === '"' || ch === "'") { quote = ch; current += ch; continue; }
    if (ch === '[') depth += 1;
    if (ch === ']') depth -= 1;
    if (depth === 0 && ch === separator) { parts.push(current); current = ''; continue; }
    current += ch;
  }
  parts.push(current);
  return parts;
}

function parseCompound(text) {
  const compound = { tag: null, id: null, classes: [], attrs: [] };
  let rest = text.trim();
  if (!rest) throw new Error('Empty compound selector');
  const tagMatch = rest.match(/^(\*|[a-zA-Z][a-zA-Z0-9-]*)/);
  if (tagMatch) {
    compound.tag = tagMatch[1] === '*' ? null : tagMatch[1].toUpperCase();
    rest = rest.slice(tagMatch[1].length);
  }
  while (rest) {
    let match;
    if ((match = rest.match(/^#([\w-]+)/))) {
      compound.id = match[1];
    } else if ((match = rest.match(/^\.([\w-]+)/))) {
      compound.classes.push(match[1]);
    } else if ((match = rest.match(/^\[\s*([\w-]+)\s*(?:([*^$~]?=)\s*(?:"([^"]*)"|'([^']*)'|([^\]\s]+)))?\s*\]/))) {
      const value = match[3] !== undefined ? match[3] : (match[4] !== undefined ? match[4] : match[5]);
      compound.attrs.push({ name: match[1].toLowerCase(), op: match[2] || null, value: value === undefined ? null : value });
    } else {
      throw new Error('Unsupported selector syntax in fake DOM: "' + text + '"');
    }
    rest = rest.slice(match[0].length);
  }
  return compound;
}

function parseComplex(text) {
  const tokens = [];
  let current = '';
  let depth = 0;
  let quote = null;
  const flush = () => { if (current.trim()) tokens.push(current.trim()); current = ''; };
  for (const ch of text) {
    if (quote) { if (ch === quote) quote = null; current += ch; continue; }
    if (ch === '"' || ch === "'") { quote = ch; current += ch; continue; }
    if (ch === '[') depth += 1;
    if (ch === ']') depth -= 1;
    if (depth === 0 && (ch === '>' || ch === '+' || ch === '~')) {
      if (ch !== '>') throw new Error('Unsupported combinator in fake DOM: "' + text + '"');
      flush(); tokens.push('>'); continue;
    }
    if (depth === 0 && /\s/.test(ch)) { flush(); continue; }
    current += ch;
  }
  flush();
  const parts = [];
  let combinator = ' ';
  for (const token of tokens) {
    if (token === '>') { combinator = '>'; continue; }
    parts.push({ combinator, compound: parseCompound(token) });
    combinator = ' ';
  }
  if (!parts.length) throw new Error('Empty selector');
  return parts;
}

function parseSelectorList(selector) {
  return splitTopLevel(String(selector), ',').map((part) => parseComplex(part));
}

function matchesCompound(el, compound) {
  if (!el || el.nodeType !== ELEMENT_NODE) return false;
  if (compound.tag && el.tagName !== compound.tag) return false;
  if (compound.id !== null && el.getAttribute('id') !== compound.id) return false;
  if (compound.classes.length) {
    const classes = (el.getAttribute('class') || '').split(/\s+/);
    if (!compound.classes.every((name) => classes.includes(name))) return false;
  }
  for (const attr of compound.attrs) {
    const actual = el.getAttribute(attr.name);
    if (actual === null) return false;
    if (!attr.op) continue;
    const expected = attr.value;
    if (attr.op === '=' && actual !== expected) return false;
    if (attr.op === '*=' && !actual.includes(expected)) return false;
    if (attr.op === '^=' && !actual.startsWith(expected)) return false;
    if (attr.op === '$=' && !actual.endsWith(expected)) return false;
    if (attr.op === '~=' && !actual.split(/\s+/).includes(expected)) return false;
  }
  return true;
}

function matchesComplex(el, parts, index) {
  if (!matchesCompound(el, parts[index].compound)) return false;
  if (index === 0) return true;
  if (parts[index].combinator === '>') {
    return matchesComplex(el.parentElement, parts, index - 1);
  }
  for (let ancestor = el.parentElement; ancestor; ancestor = ancestor.parentElement) {
    if (matchesComplex(ancestor, parts, index - 1)) return true;
  }
  return false;
}

function matchesList(el, list) {
  return list.some((parts) => matchesComplex(el, parts, parts.length - 1));
}

function descendants(node, includeSelf) {
  const out = [];
  const visit = (current) => {
    for (const child of current.childNodes) {
      if (child.nodeType === ELEMENT_NODE) {
        out.push(child);
        visit(child);
      }
    }
  };
  if (includeSelf && node.nodeType === ELEMENT_NODE) out.push(node);
  visit(node);
  return out;
}

/* ------------------------------ elements ------------------------------- */

class FakeElement extends FakeNode {
  constructor(doc, tagName) {
    super(doc, ELEMENT_NODE);
    this.tagName = String(tagName).toUpperCase();
    this.localName = this.tagName.toLowerCase();
    this._attrs = new Map();
    this._value = null;
    this._checked = null;
    this._selected = null;
    this.style = createStyle(this);
    this.dataset = createDataset(this);
    this.classList = createClassList(this);
  }

  get nodeName() { return this.tagName; }
  get children() { return this.childNodes.filter((node) => node.nodeType === ELEMENT_NODE); }
  get firstElementChild() { return this.children[0] || null; }
  get lastElementChild() { const kids = this.children; return kids[kids.length - 1] || null; }

  get nextElementSibling() {
    for (let cursor = this.nextSibling; cursor; cursor = cursor.nextSibling) {
      if (cursor.nodeType === ELEMENT_NODE) return cursor;
    }
    return null;
  }

  getAttribute(name) {
    const key = String(name).toLowerCase();
    return this._attrs.has(key) ? this._attrs.get(key) : null;
  }

  setAttribute(name, value) {
    const key = String(name).toLowerCase();
    const text = String(value);
    this._attrs.set(key, text);
    if (key === 'style') this.style._parse(text);
  }

  hasAttribute(name) { return this._attrs.has(String(name).toLowerCase()); }

  removeAttribute(name) {
    const key = String(name).toLowerCase();
    this._attrs.delete(key);
    if (key === 'style') this.style._clear();
  }

  get attributes() { return [...this._attrs].map(([name, value]) => ({ name, value })); }

  get id() { return this.getAttribute('id') || ''; }
  set id(value) { this.setAttribute('id', value); }
  get className() { return this.getAttribute('class') || ''; }
  set className(value) { this.setAttribute('class', value); }
  get title() { return this.getAttribute('title') || ''; }
  set title(value) { this.setAttribute('title', value); }
  get name() { return this.getAttribute('name') || ''; }
  set name(value) { this.setAttribute('name', value); }
  get placeholder() { return this.getAttribute('placeholder') || ''; }
  set placeholder(value) { this.setAttribute('placeholder', value); }
  get href() { return this.getAttribute('href') || ''; }
  set href(value) { this.setAttribute('href', value); }
  get src() { return this.getAttribute('src') || ''; }
  set src(value) { this.setAttribute('src', value); }
  get alt() { return this.getAttribute('alt') || ''; }
  set alt(value) { this.setAttribute('alt', value); }
  get download() { return this.getAttribute('download') || ''; }
  set download(value) { this.setAttribute('download', value); }
  get htmlFor() { return this.getAttribute('for') || ''; }
  set htmlFor(value) { this.setAttribute('for', value); }
  get lang() { return this.getAttribute('lang') || ''; }
  set lang(value) { this.setAttribute('lang', value); }

  get type() {
    const value = this.getAttribute('type');
    if (value) return value.toLowerCase();
    if (this.tagName === 'INPUT') return 'text';
    if (this.tagName === 'BUTTON') return 'submit';
    return '';
  }

  set type(value) { this.setAttribute('type', value); }

  _setBool(attr, value) {
    if (value) this.setAttribute(attr, '');
    else this.removeAttribute(attr);
  }

  get disabled() { return this.hasAttribute('disabled'); }
  set disabled(value) { this._setBool('disabled', value); }
  get hidden() { return this.hasAttribute('hidden'); }
  set hidden(value) { this._setBool('hidden', value); }
  get readOnly() { return this.hasAttribute('readonly'); }
  set readOnly(value) { this._setBool('readonly', value); }

  get tabIndex() {
    const raw = this.getAttribute('tabindex');
    if (raw !== null && raw.trim() !== '' && Number.isFinite(Number(raw))) return Number(raw);
    return ['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA'].includes(this.tagName) ? 0 : -1;
  }

  set tabIndex(value) { this.setAttribute('tabindex', String(value)); }

  get checked() { return this._checked !== null ? this._checked : this.hasAttribute('checked'); }
  set checked(value) { this._checked = Boolean(value); }

  get options() {
    return this.tagName === 'SELECT' ? this.querySelectorAll('option') : undefined;
  }

  get selected() { return this._selected !== null ? this._selected : this.hasAttribute('selected'); }

  set selected(value) {
    const select = this.closest('select');
    if (value && select) {
      for (const option of select.options) option._selected = option === this;
    } else {
      this._selected = Boolean(value);
    }
  }

  get selectedIndex() {
    if (this.tagName !== 'SELECT') return undefined;
    const options = this.options;
    const index = options.findIndex((option) => option.selected);
    return index >= 0 ? index : (options.length ? 0 : -1);
  }

  get value() {
    if (this.tagName === 'SELECT') {
      const options = this.options;
      const chosen = options.find((option) => option.selected) || options[0];
      return chosen ? chosen.value : '';
    }
    if (this.tagName === 'OPTION') {
      return this.hasAttribute('value') ? this.getAttribute('value') : this.textContent.trim();
    }
    if (this._value !== null) return this._value;
    if (this.tagName === 'TEXTAREA') return this.textContent;
    const attr = this.getAttribute('value');
    if (attr !== null) return attr;
    return this.tagName === 'INPUT' && (this.type === 'checkbox' || this.type === 'radio') ? 'on' : '';
  }

  set value(value) {
    const text = value === null || value === undefined ? '' : String(value);
    if (this.tagName === 'SELECT') {
      let found = false;
      for (const option of this.options) {
        const match = !found && option.value === text;
        option._selected = match;
        if (match) found = true;
      }
      return;
    }
    if (this.tagName === 'OPTION') {
      this.setAttribute('value', text);
      return;
    }
    this._value = text;
  }

  get innerHTML() { return this.textContent; }

  set innerHTML(markup) {
    for (const child of this.childNodes) child.parentNode = null;
    this.childNodes = [];
    for (const node of parseFragment(this.ownerDocument, String(markup || ''))) this.appendChild(node);
  }

  get innerText() { return this.textContent; }
  set innerText(value) { this.textContent = value; }

  matches(selector) { return matchesList(this, parseSelectorList(selector)); }

  closest(selector) {
    const list = parseSelectorList(selector);
    for (let cursor = this; cursor && cursor.nodeType === ELEMENT_NODE; cursor = cursor.parentNode) {
      if (matchesList(cursor, list)) return cursor;
    }
    return null;
  }

  querySelectorAll(selector) {
    const list = parseSelectorList(selector);
    return descendants(this, false).filter((el) => matchesList(el, list));
  }

  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  getElementsByTagName(tag) { return this.querySelectorAll(tag); }

  focus() {
    const doc = this.ownerDocument;
    if (!doc || !doc.contains(this)) return;
    doc._activeElement = this;
    this.dispatchEvent(new FakeEvent('focus'));
    this.dispatchEvent(new FakeEvent('focusin', { bubbles: true }));
  }

  blur() {
    const doc = this.ownerDocument;
    if (doc && doc._activeElement === this) doc._activeElement = null;
  }

  click() { this.dispatchEvent(new FakeEvent('click', { bubbles: true, cancelable: true })); }

  getBoundingClientRect() { return { top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }; }
  scrollIntoView() {}
}

/* Tiny well-formed-markup parser for innerHTML and page snapshots. */
function parseFragment(doc, markup) {
  const root = new FakeElement(doc, 'template-root');
  const stack = [root];
  const pattern = /<!--[\s\S]*?-->|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:\s+[^\s"'>\/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*(\/?)>|([^<]+|<)/g;
  let match;
  while ((match = pattern.exec(markup))) {
    const top = stack[stack.length - 1];
    if (match[1]) {
      const tag = match[1].toUpperCase();
      for (let i = stack.length - 1; i > 0; i -= 1) {
        if (stack[i].tagName === tag) { stack.length = i; break; }
      }
    } else if (match[2]) {
      const el = new FakeElement(doc, match[2]);
      const attrPattern = /([^\s"'>\/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
      let attrMatch;
      while ((attrMatch = attrPattern.exec(match[3] || ''))) {
        const raw = attrMatch[2] !== undefined ? attrMatch[2] : (attrMatch[3] !== undefined ? attrMatch[3] : (attrMatch[4] || ''));
        el.setAttribute(attrMatch[1], decodeEntities(raw));
      }
      top.appendChild(el);
      if (!match[4] && !VOID_TAGS.has(el.localName)) stack.push(el);
    } else if (match[5] !== undefined) {
      top.appendChild(new FakeText(doc, decodeEntities(match[5])));
    }
  }
  const nodes = [...root.childNodes];
  for (const node of nodes) root.removeChild(node);
  return nodes;
}

class FakeDocument extends FakeNode {
  constructor(errorSink) {
    super(null, DOCUMENT_NODE, errorSink);
    this._errorSink = errorSink;
    this.readyState = 'loading';
    this.cookie = '';
    this._activeElement = null;
    this._windowEvents = null;
    this.documentElement = new FakeElement(this, 'html');
    this.appendChild(this.documentElement);
    this.head = new FakeElement(this, 'head');
    this.body = new FakeElement(this, 'body');
    this.documentElement.appendChild(this.head);
    this.documentElement.appendChild(this.body);
  }

  get activeElement() {
    const active = this._activeElement;
    return active && this.contains(active) ? active : this.body;
  }

  createElement(tag) { return new FakeElement(this, tag); }
  createTextNode(text) { return new FakeText(this, text); }

  getElementById(id) {
    return descendants(this.documentElement, true).find((el) => el.getAttribute('id') === String(id)) || null;
  }

  querySelectorAll(selector) {
    const list = parseSelectorList(selector);
    return descendants(this.documentElement, true).filter((el) => matchesList(el, list));
  }

  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  getElementsByTagName(tag) { return this.querySelectorAll(tag); }
}

/* --------------------------- page harness ------------------------------ */

function buildTree(doc, parent, node) {
  if (node.text !== undefined) {
    parent.appendChild(new FakeText(doc, node.text));
    return;
  }
  const el = new FakeElement(doc, node.tag);
  for (const [name, value] of node.attrs || []) el.setAttribute(name, value === null ? '' : value);
  parent.appendChild(el);
  for (const child of node.children || []) buildTree(doc, el, child);
}

function createHarness(options) {
  const opts = options || {};
  const pageErrors = [];
  const consoleCalls = { log: [], info: [], warn: [], error: [], debug: [] };
  const alerts = [];
  const blobs = [];
  const fetchCalls = [];
  const timers = [];
  const errorSink = (err) => pageErrors.push(err && err.stack ? String(err.stack) : String(err));

  const doc = new FakeDocument(errorSink);
  const windowEvents = new FakeEventTarget(errorSink);
  doc._windowEvents = windowEvents;

  if (opts.body) {
    for (const [name, value] of opts.body.attrs || []) doc.body.setAttribute(name, value === null ? '' : value);
    for (const child of opts.body.children || []) buildTree(doc, doc.body, child);
  }

  const storage = new Map(Object.entries(opts.localStorage || {}));
  const localStorage = {
    getItem: (key) => (storage.has(String(key)) ? storage.get(String(key)) : null),
    setItem: (key, value) => { storage.set(String(key), String(value)); },
    removeItem: (key) => { storage.delete(String(key)); },
    clear: () => storage.clear(),
  };

  const routes = opts.fetchRoutes || {};
  async function fakeFetch(url) {
    const text = String(url);
    fetchCalls.push(text);
    const pathOnly = text.split('?')[0];
    const route = routes[text] || routes[pathOnly];
    if (!route) return { ok: false, status: 404, json: async () => ({ error: 'not found' }), text: async () => '' };
    if (route.reject) throw new Error(route.reject);
    const status = route.status || 200;
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => JSON.parse(JSON.stringify(route.json)),
      text: async () => JSON.stringify(route.json),
    };
  }

  class FakeBlob {
    constructor(parts, blobOptions) {
      this.parts = parts;
      this.type = (blobOptions && blobOptions.type) || '';
      this.text = (parts || []).map((part) => String(part)).join('');
      blobs.push(this);
    }
  }

  const NodeURL = URL;
  class FakeURL extends NodeURL {
    static createObjectURL(blob) { return 'blob:fake/' + blobs.indexOf(blob); }
    static revokeObjectURL() {}
  }

  const record = (kind) => (...args) => {
    consoleCalls[kind].push(args.map((arg) => (arg && arg.stack ? String(arg.stack) : (typeof arg === 'string' ? arg : safeJson(arg)))).join(' '));
  };

  const sandbox = {
    document: doc,
    localStorage,
    console: { log: record('log'), info: record('info'), warn: record('warn'), error: record('error'), debug: record('debug') },
    fetch: fakeFetch,
    alert: (message) => alerts.push(String(message)),
    setTimeout: (fn, ms) => { timers.push({ fn, ms: Number(ms) || 0 }); return timers.length; },
    clearTimeout: (handle) => { if (timers[handle - 1]) timers[handle - 1].fn = null; },
    Event: FakeEvent,
    KeyboardEvent: FakeEvent,
    CustomEvent: FakeEvent,
    Node: { ELEMENT_NODE, TEXT_NODE, DOCUMENT_NODE },
    Blob: FakeBlob,
    URL: FakeURL,
    URLSearchParams,
    atob,
    btoa,
    location: { pathname: opts.pathname || '/', href: 'http://localhost' + (opts.pathname || '/'), search: '', hash: '' },
    navigator: { clipboard: { writeText: async () => {} }, language: 'zh-CN' },
    addEventListener: (type, fn, o) => windowEvents.addEventListener(type, fn, o),
    removeEventListener: (type, fn) => windowEvents.removeEventListener(type, fn),
    dispatchEvent: (evt) => { if (!evt.target) evt.target = windowEvents; windowEvents._invoke(evt); return !evt.defaultPrevented; },
    getComputedStyle: (el) => el.style,
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }),
  };
  Object.assign(sandbox, opts.globals || {});
  const context = vm.createContext(sandbox);
  vm.runInContext('globalThis.window = globalThis; globalThis.self = globalThis;', context);
  doc.defaultView = vm.runInContext('globalThis', context);

  const onUnhandled = (err) => errorSink(err);
  process.on('unhandledRejection', onUnhandled);

  const harness = {
    document: doc,
    window: doc.defaultView,
    context,
    pageErrors,
    consoleCalls,
    alerts,
    blobs,
    fetchCalls,
    storage,
    run(code, filename) {
      try {
        return vm.runInContext(code, context, { filename: filename || 'inline.js' });
      } catch (err) {
        errorSink(err);
        return undefined;
      }
    },
    loadStatic(relPath) {
      const fullPath = path.join(opts.staticRoot, relPath);
      return harness.run(fs.readFileSync(fullPath, 'utf8'), relPath);
    },
    async runPageScripts(scripts, allow) {
      const allowed = new Set(allow || []);
      const deferred = [];
      for (const script of scripts || []) {
        if (script.inline !== undefined && script.inline !== null) {
          harness.run(script.inline, 'inline-script.js');
          continue;
        }
        const src = String(script.src || '');
        if (!src.startsWith('/static/')) continue;
        const rel = src.slice('/static/'.length).split('?')[0];
        if (!allowed.has(rel)) continue;
        if (script.async) throw new Error('async script would race DOMContentLoaded: ' + src);
        if (script.defer) deferred.push(rel);
        else harness.loadStatic(rel);
      }
      // Parsing is done: deferred scripts run while readyState is "interactive",
      // just before DOMContentLoaded (see domContentLoaded()).
      doc.readyState = 'interactive';
      for (const rel of deferred) harness.loadStatic(rel);
      await harness.microtasks();
    },
    async microtasks() {
      await new Promise((resolve) => setImmediate(resolve));
      await new Promise((resolve) => setImmediate(resolve));
    },
    async domContentLoaded() {
      doc.readyState = 'interactive';
      doc.dispatchEvent(new FakeEvent('DOMContentLoaded', { bubbles: true }));
      doc.readyState = 'complete';
      windowEvents._invoke(Object.assign(new FakeEvent('load'), { target: doc }));
      await harness.flush();
    },
    async flush(rounds) {
      const limit = rounds || 20;
      for (let i = 0; i < limit; i += 1) {
        await new Promise((resolve) => setImmediate(resolve));
        const pending = timers.splice(0, timers.length).filter((timer) => timer.fn);
        for (const timer of pending) {
          try {
            const result = timer.fn({ timeRemaining: () => 0 });
            if (result && typeof result.then === 'function') result.then(undefined, errorSink);
          } catch (err) {
            errorSink(err);
          }
        }
        await new Promise((resolve) => setImmediate(resolve));
      }
    },
    $(selector) { return doc.querySelector(selector); },
    $$(selector) { return doc.querySelectorAll(selector); },
    event(type, init) { return new FakeEvent(type, init); },
    async select(selector, value) {
      const el = doc.querySelector(selector);
      if (!el) throw new Error('select(): no element for ' + selector);
      el.value = value;
      el.dispatchEvent(new FakeEvent('change', { bubbles: true }));
      await harness.flush();
      return el;
    },
    async key(target, key, init) {
      const el = target || doc.activeElement;
      const evt = new FakeEvent('keydown', Object.assign({ bubbles: true, cancelable: true, key }, init || {}));
      el.dispatchEvent(evt);
      await harness.flush();
      return evt;
    },
    dispose() {
      process.removeListener('unhandledRejection', onUnhandled);
    },
  };
  return harness;
}

function safeJson(value) {
  try {
    return JSON.stringify(value);
  } catch (err) {
    return String(value);
  }
}

function readPayload() {
  const raw = fs.readFileSync(0, 'utf8');
  return raw ? JSON.parse(raw) : null;
}

function emit(value) {
  // Synchronous write: piped stdout is async in node and could be truncated.
  fs.writeSync(1, '@@RESULT ' + JSON.stringify(value) + '\n');
}

module.exports = {
  FakeDocument,
  FakeElement,
  FakeEvent,
  createHarness,
  emit,
  parseFragment,
  readPayload,
};
