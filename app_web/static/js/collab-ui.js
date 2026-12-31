/** Optional collaboration dialog and page-scoped form synchronisation. */
(function () {
  'use strict';
  var safeKey = /^[A-Za-z][A-Za-z0-9_.-]{0,63}$/;
  function validKey(key) {
    return safeKey.test(key) && !['constructor', 'prototype', '__proto__'].includes(key);
  }
  function parseFragment(fragment) {
    var match = /^#collab=([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)$/.exec(fragment);
    return match ? {session_id: match[1], join_token: match[2]} : null;
  }
  function shareLink(url, sessionId, token) {
    var link = new URL(url);
    link.hash = 'collab=' + sessionId + '.' + token;
    return link.href;
  }
  function syncable(field) {
    if (!field.name || !validKey(field.name) || /csrf/i.test(field.name)) return false;
    var tag = field.tagName.toLowerCase();
    return tag === 'textarea' || tag === 'select' ||
      (tag === 'input' && ['text', 'number', 'checkbox', 'hidden'].includes(field.type));
  }
  function buildPatch(page, fields) {
    var values = {};
    Array.from(fields).filter(syncable).forEach(function (field) {
      values[field.name] = field.type === 'checkbox' ? field.checked : field.value;
    });
    var patch = {};
    if (validKey(page)) patch[page] = values;
    return patch;
  }
  function applyPatch(page, fields, patch) {
    if (!patch || !Object.prototype.hasOwnProperty.call(patch, page)) return;
    var values = patch[page];
    if (!values || typeof values !== 'object' || Array.isArray(values)) return;
    var changed = [];
    Array.from(fields).filter(syncable).forEach(function (field) {
      if (!Object.prototype.hasOwnProperty.call(values, field.name)) return;
      var value = values[field.name];
      if (field.type === 'checkbox') {
        if (typeof value !== 'boolean') return;
        if (field.checked !== value) changed.push(field);
        field.checked = value;
      } else {
        if (typeof value !== 'string') return;
        if (field.value !== value) {
          var sheet = field._datalabSpreadsheet;
          var restore = sheet ? preserveSheetFocus(sheet) : function () {};
          if (sheet && sheet.loadFromText(value) === false) return;
          field.value = value;
          restore();
          changed.push(field);
        }
      }
    });
    return changed;
  }
  function preserveSheetFocus(sheet) {
    var active = document.activeElement, table = sheet._tableEl;
    if (!table || !sheet._modalEl.classList.contains('open') || !table.contains(active) ||
        active.getAttribute('contenteditable') !== 'true') return function () {};
    var row = active.dataset.row === undefined ? -1 : Number(active.dataset.row);
    var col = Number(active.dataset.col), offsets = null;
    var selection = window.getSelection && window.getSelection();
    if (selection && selection.rangeCount) {
      var range = selection.getRangeAt(0);
      if (active.contains(range.startContainer) && active.contains(range.endContainer)) {
        var prefix = document.createRange();
        prefix.selectNodeContents(active); prefix.setEnd(range.startContainer, range.startOffset);
        var start = prefix.toString().length;
        prefix.setEnd(range.endContainer, range.endOffset);
        offsets = [start, prefix.toString().length];
      }
    }
    return function () {
      var section = table.querySelector(row < 0 ? 'thead' : 'tbody');
      var tr = section.rows[row < 0 ? 0 : Math.min(row, section.rows.length - 1)];
      var cell = tr && tr.children[Math.min(col + 1, tr.children.length - 1)];
      if (!cell || cell.getAttribute('contenteditable') !== 'true') return;
      sheet._setGridTabStop(cell); cell.focus();
      if (offsets) {
        var range = document.createRange(), text = cell.firstChild || cell;
        var length = cell.firstChild ? cell.textContent.length : 0;
        range.setStart(text, Math.min(offsets[0], length));
        range.setEnd(text, Math.min(offsets[1], length));
        selection.removeAllRanges(); selection.addRange(range);
      }
    };
  }
  function patchFits(patch) {
    // Python's validator uses json.dumps(..., ensure_ascii=False), with spaces.
    var json = JSON.stringify(patch), separators = 0, quoted = false, escaped = false;
    for (var ch of json) {
      if (escaped) { escaped = false; continue; }
      if (quoted && ch === '\\') { escaped = true; continue; }
      if (ch === '"') quoted = !quoted;
      if (!quoted && (ch === ',' || ch === ':')) separators++;
    }
    return new TextEncoder().encode(json).length + separators <= 64 * 1024;
  }

  function debounce(callback, delay) {
    var timer;
    function run() { clearTimeout(timer); timer = setTimeout(callback, delay); }
    run.cancel = function () { clearTimeout(timer); };
    return run;
  }
  window.DATALAB_COLLAB_UI = {
    parseFragment: parseFragment, shareLink: shareLink, buildPatch: buildPatch,
    applyPatch: applyPatch, patchFits: patchFits, debounce: debounce
  };

  function boot() {
    var dialog = document.getElementById('collab-dialog');
    if (!dialog) return;
    var api = window.DATALAB_COLLAB;
    var page = document.body.dataset.collabPage;
    var main = document.querySelector('main');
    var name = document.getElementById('collab-name');
    var link = document.getElementById('collab-link');
    var status = document.getElementById('collab-status');
    var participants = document.getElementById('collab-participants');
    var create = document.getElementById('collab-create');
    var join = document.getElementById('collab-join');
    var leave = document.getElementById('collab-leave');
    var invitation = parseFragment(window.location.hash);
    var opener = null, applying = false, active = false, busy = false, dirty = false;
    var suspended = false, resumeActive = false;
    var backgrounds = Array.from(document.querySelectorAll('body > header, body > main, body > footer'));
    var oldInert = [], participantRequest = 0, operation = 0, pendingValues = {};
    function t(key) { var fullKey = 'collab.' + key; return window.i18nModule.t(fullKey); }
    function notice(key, extra) { status.textContent = t(key) + (extra ? ' ' + extra : ''); }
    function fields() { return main.querySelectorAll('form input, form textarea, form select'); }
    function buttons() {
      create.disabled = busy || active;
      join.disabled = busy || active || !invitation;
      leave.disabled = !active;
    }
    function open() {
      if (!dialog.hidden) return;
      opener = document.activeElement;
      oldInert = backgrounds.map(function (element) { return !!element.inert; });
      backgrounds.forEach(function (element) { element.inert = true; });
      dialog.hidden = false;
      name.focus();
    }
    function close() {
      dialog.hidden = true;
      backgrounds.forEach(function (element, i) { element.inert = oldInert[i]; });
      if (opener && opener.focus) opener.focus();
    }
    document.getElementById('collab-open').addEventListener('click', open);
    document.getElementById('collab-close').addEventListener('click', close);
    dialog.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') { event.preventDefault(); close(); }
      if (event.key !== 'Tab') return;
      var items = Array.from(dialog.querySelectorAll('button, input')).filter(function (el) {
        return !el.disabled && !el.hidden && el.tabIndex !== -1;
      });
      var index = items.indexOf(document.activeElement);
      event.preventDefault();
      items[(index + (event.shiftKey ? -1 : 1) + items.length) % items.length].focus();
    });
    function renderParticipants(names) {
      participants.replaceChildren();
      names.forEach(function (value) {
        var item = document.createElement('li');
        item.textContent = value;
        participants.appendChild(item);
      });
    }
    async function refreshParticipants() {
      if (!invitation || !active) return;
      var expected = invitation, requestId = ++participantRequest;
      try {
        var response = await fetch('/collab/session/' + expected.session_id, {
          headers: {'X-Collab-Token': expected.join_token}, credentials: 'same-origin'
        });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        var snapshot = await response.json();
        if (active && invitation === expected && participantRequest === requestId) renderParticipants(snapshot.participants);
      } catch (error) { if (active && participantRequest === requestId) notice('error'); }
    }
    function applyPending() {
      if (!active) return;
      var patch = {}; patch[page] = pendingValues;
      applying = true;
      try {
        applyPatch(page, fields(), patch);
        Array.from(fields()).filter(syncable).forEach(function (field) { delete pendingValues[field.name]; });
      } finally { applying = false; }
    }
    var panel = document.getElementById('dynamic-params-container');
    var mutationObserver = null;
    if (panel && typeof MutationObserver === 'function') {
      mutationObserver = new MutationObserver(applyPending);
    }
    function receive(patch) {
      if (dirty || !patch || !patch[page]) return;
      pendingValues = Object.assign({}, patch[page]);
      applying = true;
      try {
        // Selectors may rebuild the parameter DOM. Apply them first, then
        // query the new fields; unchanged selectors must not reset parameters.
        Array.from(fields()).filter(function (field) {
          return field.tagName.toLowerCase() === 'select';
        }).forEach(function (field) {
          (applyPatch(page, [field], patch) || []).forEach(function (changed) {
            changed.dispatchEvent(new Event('change', {bubbles: true}));
          });
        });
        (applyPatch(page, fields(), patch) || []).forEach(function (field) {
          field.dispatchEvent(new Event('change', {bubbles: true}));
        });
        Array.from(fields()).filter(syncable).forEach(function (field) { delete pendingValues[field.name]; });
      } finally { applying = false; }
    }
    function send() {
      if (!active || applying) return;
      var patch = buildPatch(page, fields());
      patch[page] = Object.assign({}, pendingValues, patch[page]);
      if (!patchFits(patch)) { notice('tooLarge'); return; }
      try { api.sendStateUpdate(patch); dirty = false; } catch (error) { notice('error'); }
    }
    var schedule = debounce(send, 300);
    ['input', 'change'].forEach(function (event) {
      main.addEventListener(event, function (e) {
        if (!applying && active) {
          dirty = true;
          if (e.target && e.target.name === 'method') pendingValues = {};
          schedule();
        }
      });
    });
    async function enter(makeSession, preserveDraft) {
      if (!name.value.trim()) { notice('nameRequired'); name.focus(); return; }
      var entering = ++operation;
      busy = true; buttons();
      try {
        schedule.cancel();
        if (!preserveDraft) dirty = false;
        if (makeSession) {
          var created = await api.createSession();
          if (entering !== operation) return;
          invitation = created;
        }
        link.value = shareLink(window.location.href, invitation.session_id, invitation.join_token);
        await api.joinSession(invitation.session_id, invitation.join_token, name.value.trim(), receive);
        if (entering === operation) notice('connected');
      } catch (error) { if (entering === operation) { active = false; notice('error'); } }
      finally { if (entering === operation) { busy = false; buttons(); } }
    }
    create.addEventListener('click', function () { enter(true); });
    join.addEventListener('click', function () { enter(false); });
    leave.addEventListener('click', function () {
      operation++; busy = false; pendingValues = {}; dirty = false;
      schedule.cancel(); active = false; api.leaveSession();
      renderParticipants([]); notice('disconnected'); buttons();
    });
    document.getElementById('collab-copy').addEventListener('click', async function () {
      try { await navigator.clipboard.writeText(link.value); notice('copied'); }
      catch (error) { notice('copyFailed'); link.focus(); link.select(); }
    });
    var onSessionState = function (event) {
      var snapshot = event.detail;
      participantRequest++; active = true; buttons(); renderParticipants(snapshot.participants);
      receive(snapshot.shared_state);
      if (dirty) schedule();
      else if (!Object.prototype.hasOwnProperty.call(snapshot.shared_state, page)) send();
    };
    var onJoined = function (event) { notice('joined', event.detail.participant); refreshParticipants(); };
    var onLeft = function (event) { notice('left', event.detail.participant); refreshParticipants(); };
    var onError = function (event) {
      notice(event.detail.code === 'patch_too_large' ? 'tooLarge' :
        event.detail.code === 'unauthorized_or_state_too_large' ? 'stateError' : 'error');
    };
    var onDisconnect = function () {
      active = false; schedule.cancel(); buttons(); notice('disconnected');
    };
    function attach() {
      window.addEventListener('collab:session_state', onSessionState);
      window.addEventListener('collab:joined', onJoined);
      window.addEventListener('collab:left', onLeft);
      window.addEventListener('collab:error', onError);
      window.addEventListener('collab:disconnect', onDisconnect);
      if (mutationObserver) mutationObserver.observe(panel, {childList: true, subtree: true});
    }
    function detach() {
      if (window.removeEventListener) {
        window.removeEventListener('collab:session_state', onSessionState);
        window.removeEventListener('collab:joined', onJoined);
        window.removeEventListener('collab:left', onLeft);
        window.removeEventListener('collab:error', onError);
        window.removeEventListener('collab:disconnect', onDisconnect);
      }
      if (mutationObserver && typeof mutationObserver.disconnect === 'function') mutationObserver.disconnect();
    }
    function suspend(event) {
      if (!event.persisted || suspended) return teardown();
      suspended = true;
      resumeActive = active;
      operation++; busy = false; schedule.cancel(); active = false; participantRequest++;
      detach();
      if (api.teardown) api.teardown();
      else api.leaveSession();
      buttons();
    }
    function resume(event) {
      if (!event.persisted || !suspended) return;
      suspended = false;
      attach();
      if (resumeActive && invitation) enter(false, true);
      resumeActive = false;
    }
    function teardown() {
      operation++; busy = false; pendingValues = {}; dirty = false;
      schedule.cancel(); active = false; participantRequest++;
      detach();
      if (window.removeEventListener) {
        window.removeEventListener('pagehide', suspend);
        window.removeEventListener('pageshow', resume);
      }
      var callbacks = window.DATALAB_PAGE_TEARDOWN || [];
      var index = callbacks.indexOf(teardown);
      if (index !== -1) callbacks.splice(index, 1);
      if (api.teardown) api.teardown();
      else api.leaveSession();
      renderParticipants([]); buttons(); notice('disconnected');
    }
    attach();
    window.addEventListener('pagehide', suspend);
    window.addEventListener('pageshow', resume);
    window.DATALAB_PAGE_TEARDOWN = window.DATALAB_PAGE_TEARDOWN || [];
    window.DATALAB_PAGE_TEARDOWN.push(teardown);
    buttons();
    if (window.location.hash.startsWith('#collab=')) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
      open(); notice(invitation ? 'invited' : 'invalidLink');
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
