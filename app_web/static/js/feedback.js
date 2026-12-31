/**
 * DataLab Web — visible, screen-reader-announced feedback for client-side
 * actions that used to fail silently (only a console.warn): copying LaTeX to
 * the clipboard and embedding the PDF preview.
 *
 * Exposes window.DataLabFeedback = { announce, showError, clearError,
 * copyCode, pdfPreviewFailed }. Message text comes from i18n.js; each notice
 * carries data-i18n so a later language switch re-translates it.
 */
(function () {
  'use strict';

  var FALLBACK_TEXT = {
    'btn.copied': '已复制 / Copied',
    'feedback.copyFailed': '复制失败，代码已选中，请手动复制。 / Copy failed; the code is selected, copy it manually.',
    'feedback.pdfPreviewFailed': 'PDF 预览加载失败，请使用“下载 PDF”。 / PDF preview failed to load; use “Download PDF”.'
  };

  function translate(key) {
    var i18n = window.i18nModule;
    var text = i18n && typeof i18n.t === 'function' ? i18n.t(key) : '';
    return text && text !== key ? text : (FALLBACK_TEXT[key] || key);
  }

  var statusRegion = null;

  // Polite announcement for transient success messages (e.g. "Copied").
  function announce(message) {
    if (!statusRegion) {
      statusRegion = document.createElement('div');
      statusRegion.className = 'visually-hidden';
      statusRegion.setAttribute('role', 'status');
      document.body.appendChild(statusRegion);
    }
    // Clear first so repeating the same message is announced again.
    statusRegion.textContent = '';
    window.setTimeout(function () { statusRegion.textContent = message; }, 100);
  }

  // Visible, assertive error shown right after `anchor`; reused on repeat.
  function showError(anchor, key) {
    var note = anchor.nextElementSibling;
    if (!note || note.getAttribute('data-feedback') !== 'error') {
      note = document.createElement('div');
      note.className = 'flash error';
      note.setAttribute('role', 'alert');
      note.setAttribute('data-feedback', 'error');
      anchor.parentNode.insertBefore(note, anchor.nextSibling);
    }
    note.setAttribute('data-i18n', key);
    note.textContent = translate(key);
    return note;
  }

  function clearError(anchor) {
    var note = anchor.nextElementSibling;
    if (note && note.getAttribute('data-feedback') === 'error') {
      note.parentNode.removeChild(note);
    }
  }

  // Copy button handler: <pre><button data-action="copy-code"><code>…</code></pre>
  function copyCode(button) {
    var block = button.parentNode;
    var code = block.querySelector('code');
    var text = code ? code.textContent : '';

    function failed(err) {
      if (window.console) window.console.warn('Clipboard write failed:', err);
      // Leave the code selected so Ctrl/⌘+C still works without the Clipboard API.
      if (code && window.getSelection) {
        try { window.getSelection().selectAllChildren(code); } catch (e) { /* best effort */ }
      }
      showError(block, 'feedback.copyFailed');
    }

    // navigator.clipboard is undefined outside secure contexts (plain-HTTP LAN deployments).
    var clipboard = window.navigator && window.navigator.clipboard;
    if (!clipboard || typeof clipboard.writeText !== 'function') {
      failed(new Error('Clipboard API unavailable'));
      return;
    }
    var pending;
    try {
      pending = clipboard.writeText(text);
    } catch (err) {
      failed(err);
      return;
    }
    pending.then(function () {
      clearError(block);
      var label = button.textContent;
      button.textContent = '✓';
      announce(translate('btn.copied'));
      window.setTimeout(function () { button.textContent = label; }, 1500);
    }, failed);
  }

  // PDF preview embed failed: hide the blank frame and say so in the fallback note.
  function pdfPreviewFailed(container, err) {
    if (err && window.console) window.console.warn('PDF embed failed:', err);
    var frame = container.querySelector('.pdf-frame');
    if (frame) frame.style.display = 'none';
    container.style.minHeight = '0';
    var note = container.querySelector('.pdf-fallback');
    if (!note) {
      note = document.createElement('div');
      container.appendChild(note);
    }
    note.className = 'pdf-fallback flash error';
    note.setAttribute('role', 'alert');
    note.setAttribute('data-i18n', 'feedback.pdfPreviewFailed');
    note.textContent = translate('feedback.pdfPreviewFailed');
  }

  // Delegated handler for template copy buttons (avoids inline onclick).
  if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
    document.addEventListener('click', function (event) {
      var btn = event.target && event.target.closest && event.target.closest('[data-action="copy-code"]');
      if (btn) copyCode(btn);
    });
  }

  window.DataLabFeedback = {
    announce: announce,
    showError: showError,
    clearError: clearError,
    copyCode: copyCode,
    pdfPreviewFailed: pdfPreviewFailed
  };
})();
