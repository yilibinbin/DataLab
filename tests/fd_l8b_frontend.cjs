const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const modulePath = path.join(root, 'app_web/static/js/stream-submit.js');
assert.ok(fs.existsSync(modulePath), 'stream submit implementation must exist');
const source = fs.readFileSync(modulePath, 'utf8');
const caseName = process.argv[2];
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
class Element {
  constructor() { this.dataset = {}; this.attrs = {}; this.textContent = ''; this.hidden = false; this.listeners = {}; }
  setAttribute(k, v) { this.attrs[k] = v; if (k === 'data-i18n') this.dataset.i18n = v; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(k, fn) { (this.listeners[k] ||= []).push(fn); }
  dispatch(k, event = {}) { for (const fn of this.listeners[k] || []) fn(event); if (k === 'click' && this.onclick) this.onclick(event); }
}
async function main() {
  const button = new Element(); button.textContent = 'Run'; button.name = 'action'; button.value = 'calculate';
  const panel = new Element(), stage = new Element(), elapsed = new Element(), cancel = new Element();
  const form = new Element(); if (caseName !== 'normal_bfcache') form.dataset.streamEndpoint = '/api/run/stats';
  form.querySelector = () => button;
  const hiddenData = {value: 'stale', _datalabSpreadsheet: {_isTextView: false, serialize: () => 'latest grid data'}};
  form.querySelectorAll = () => [hiddenData];
  let normal = 0, submitterSeen, calls = [], writes = [], timerCount = 0, nextTimer = 0, tick, now = 0;
  const timers = new Map();
  const doc = {
    readyState: 'complete', documentElement: {lang: 'en'},
    querySelectorAll: q => q.includes('button') ? [button] : [form],
    querySelector: q => q.includes('csrf-token') ? {content: 'csrf-test'} : null,
    getElementById: id => ({'stream-progress': panel, 'stream-stage': stage, 'stream-elapsed': elapsed, 'stream-cancel': cancel})[id],
    open: () => writes.push('open'), write: html => writes.push(html), close: () => writes.push('close'),
    createElement: () => new Element(),
  };
  form.appendChild = el => { form.hiddenSubmitter = el; el.remove = () => { delete form.hiddenSubmitter; }; };
  const win = new Element(); win.location = {search: caseName === 'language' ? '?lang=en&unrelated=value' : ''};
  win.setTimeout = fn => { const id = ++nextTimer; timers.set(id, fn); return id; };
  win.clearTimeout = id => timers.delete(id);
  win.setInterval = fn => { timerCount++; tick = fn; return ++nextTimer; };
  win.clearInterval = () => { timerCount--; };
  win.i18nModule = {getLang: () => 'en', t: key => key};
  let resolveFetch;
  const deferred = new Promise(resolve => { resolveFetch = resolve; });
  const response = frames => ({status: 200, body: {getReader: () => {
    let done = false;
    return {read: async () => done ? {done: true} : (done = true, {done: false, value: new TextEncoder().encode(frames)}),
      cancel: async () => {}, releaseLock: () => {}};
  }}});
  const result = response('event: queued\ndata: {}\n\nevent: stage\ndata: {"stage":"computing"}\n\nevent: result\ndata: {"html":"<html>computed</html>"}\n\n');
  const context = {
    window: win, document: doc, console, TextDecoder, TextEncoder, AbortController, Date: {now: () => now},
    URLSearchParams,
    ReadableStream: caseName === 'unsupported' ? undefined : ReadableStream,
    FormData: class { constructor(f, s) { assert.equal(f, form); assert.equal(s, button); assert.ok(!button.disabled); if (caseName === 'spreadsheet') assert.equal(hiddenData.value, 'latest grid data'); submitterSeen = s; } },
    HTMLFormElement: {prototype: {submit() { normal++; assert.equal(form.hiddenSubmitter.name, 'action'); assert.equal(form.hiddenSubmitter.value, 'calculate'); }}},
    fetch: (url, opts) => {
      calls.push(opts); assert.equal(url, caseName === 'language' ? '/api/run/stats?lang=en' : '/api/run/stats'); assert.equal(opts.method, 'POST');
      assert.equal(opts.headers['X-CSRF-Token'], 'csrf-test');
      if (caseName === 'network' || caseName === 'submit_fallback') return Promise.reject(Error('offline'));
      if (caseName === 'status') return Promise.resolve({status: 503});
      if (caseName === 'error') return Promise.resolve(response('event: error\ndata: {"message":"broken"}\n\n'));
      if (caseName === 'eof') return Promise.resolve(response(': keep-alive\n\n'));
      if (['cancel', 'stale', 'duplicate', 'bfcache', 'initial_pageshow'].includes(caseName)) return deferred;
      return Promise.resolve(result);
    },
  };
  vm.createContext(context); vm.runInContext(source, context);
  if (caseName === 'parser') {
    const api = win.DATALAB_STREAM;
    assert.equal(typeof api.createParser, 'function');
    const events = []; const parser = api.createParser((event, data) => events.push({event, data}));
    const raw = ':comment\r\nevent: stage\r\ndata: first\r\ndata: second\r\n\r\nevent: result\ndata: final\n\n';
    for (const char of raw) parser.feed(char);
    assert.deepEqual(events, [{event: 'stage', data: 'first\nsecond'}, {event: 'result', data: 'final'}]);
    assert.equal(api.formatElapsed(0), '00:00'); assert.equal(api.formatElapsed(65000), '01:05');
    assert.equal(api.formatElapsed(3600000), '60:00'); return;
  }
  function submit() { const e = {submitter: button, defaultPrevented: false, preventDefault() {this.defaultPrevented = true;}};
    form.dispatch('submit', e); if (!e.defaultPrevented) normal++; return e; }
  form.requestSubmit = s => { assert.equal(s, button); assert.ok(!button.disabled); submit(); };
  if (caseName === 'submit_fallback') form.requestSubmit = undefined;
  vm.runInContext(fs.readFileSync(path.join(root, 'app_web/static/js/form-submit.js'), 'utf8'), context);
  submit();
  if (caseName === 'duplicate') { assert.equal(stage.textContent, 'stream.stage.queued'); assert.equal(elapsed.textContent, '00:00'); now = 65000; tick(); assert.equal(elapsed.textContent, '01:05'); submit(); assert.equal(calls.length, 1); resolveFetch(result); }
  if (['cancel', 'stale'].includes(caseName)) {
    cancel.dispatch('click'); assert.ok(calls[0].signal.aborted); assert.equal(button.disabled, false);
    assert.equal(stage.textContent, 'stream.cancelled'); assert.equal(timerCount, 0); for (const fn of timers.values()) fn(); assert.equal(button.disabled, false);
    if (caseName === 'stale') { submit(); assert.equal(calls.length, 2); cancel.dispatch('click'); }
    resolveFetch(result); await flush(); assert.deepEqual(writes, []); assert.equal(normal, 0); return;
  }
  if (caseName === 'bfcache') { win.dispatch('pageshow', {persisted: true}); assert.ok(calls[0].signal.aborted); resolveFetch(result);
    await flush(); assert.deepEqual(writes, []); assert.equal(button.disabled, false); assert.equal(timerCount, 0); return; }
  if (caseName === 'initial_pageshow') {
    for (const fn of timers.values()) fn();
    win.dispatch('pageshow', {persisted: false});
    assert.equal(calls[0].signal.aborted, false);
    assert.equal(button.disabled, true); assert.equal(timerCount, 1);
    submit(); assert.equal(calls.length, 1);
    resolveFetch(result);
  }
  if (caseName === 'normal_bfcache') {
    for (const fn of timers.values()) fn(); assert.equal(button.disabled, true);
    assert.equal(normal, 1); assert.equal(button.attrs['aria-busy'], 'true');
    win.dispatch('pageshow', {persisted: true});
    assert.equal(button.disabled, false); assert.equal(button.attrs['aria-busy'], undefined);
    assert.equal(button.textContent, 'Run');
    submit(); assert.equal(normal, 2); return;
  }
  await flush();
  if (['network', 'status', 'error', 'unsupported', 'eof', 'submit_fallback'].includes(caseName)) {
    assert.equal(normal, 1); assert.equal(form.dataset.streamEndpoint, undefined);
    assert.deepEqual(writes, []); assert.equal(timerCount, 0);
  } else { assert.deepEqual(writes, ['open', '<html>computed</html>', 'close']); assert.equal(normal, 0); assert.equal(submitterSeen, button); assert.equal(timerCount, 0); }
}
main().catch(err => { console.error(err); process.exitCode = 1; });
