/**
 * DataLabSpreadsheet — lightweight editable table component.
 *
 * Shows a compact data preview; click to open full spreadsheet in a modal.
 * Supports CSV/TSV paste, add column/row, text view toggle.
 */

;(function () {
  'use strict';

  /* ------------------------------------------------------------------ */
  /*  Constructor                                                        */
  /* ------------------------------------------------------------------ */

  function DataLabSpreadsheet(container, opts) {
    opts = opts || {};
    this.container = typeof container === 'string'
      ? document.querySelector(container) : container;
    if (!this.container) return;

    this.minRows = opts.minRows || 6;
    this.minCols = opts.minCols || 3;
    this.textareaName = opts.textareaName || 'data_text';
    this.initialData = opts.initialData || '';
    this.onSync = opts.onSync || null;
    this.fixedHeaders = opts.fixedHeaders || null;
    this._opener = null;

    this._rows = [];
    this._headers = [];

    this._build();
    if (this.fixedHeaders) {
      this._headers = this.fixedHeaders.slice();
      this.minCols = this.fixedHeaders.length;
    }
    if (this.initialData) {
      this.loadFromText(this.initialData);
    } else {
      this._ensureMinSize();
      this._render();
    }
  }

  /* ------------------------------------------------------------------ */
  /*  DOM scaffolding — compact preview + modal                          */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._build = function () {
    var self = this;
    this.container.innerHTML = '';
    this.container.classList.add('spreadsheet-root');

    // --- Compact preview bar (always visible) ---
    var preview = _el('div', 'spreadsheet-preview');
    preview.setAttribute('tabindex', '0');
    preview.setAttribute('role', 'button');

    this._previewSummary = _el('span', 'spreadsheet-preview-summary');
    this._previewSummary.textContent = '点击编辑数据…';

    var editHint = _el('span', 'spreadsheet-preview-hint');
    editHint.setAttribute('data-i18n', 'spreadsheet.clickToEdit');
    editHint.textContent = '✎ 编辑';

    // Mini table preview (shows first 2 rows)
    this._miniTable = _el('table', 'spreadsheet-mini-table');

    preview.appendChild(this._previewSummary);
    preview.appendChild(this._miniTable);
    preview.appendChild(editHint);
    preview.addEventListener('click', function () { self._openModal(); });
    preview.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); self._openModal(); } });
    this.container.appendChild(preview);
    this._previewEl = preview;

    // --- Hidden textarea for form POST ---
    this._hiddenEl = document.createElement('textarea');
    this._hiddenEl.name = this.textareaName;
    this._hiddenEl.style.display = 'none';
    this.container.appendChild(this._hiddenEl);

    // --- Modal overlay (built once, shown/hidden) ---
    this._modalEl = null;  // lazy-built on first open
    this._isTextView = false;
  };

  DataLabSpreadsheet.prototype._buildModal = function () {
    var self = this;
    var overlay = _el('div', 'spreadsheet-modal-overlay');
    overlay.addEventListener('click', function (e) { if (e.target === overlay) self._closeModal(); });

    var modal = _el('div', 'spreadsheet-modal');
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');

    // Modal header
    var header = _el('div', 'spreadsheet-modal-header');
    var title = _el('span', 'spreadsheet-modal-title');
    title.setAttribute('data-i18n', 'spreadsheet.editData');
    title.textContent = '编辑数据';
    title.id = 'spreadsheet-dialog-title-' + Math.random().toString(36).slice(2);
    modal.setAttribute('aria-labelledby', title.id);
    var closeBtn = _el('button', 'spreadsheet-modal-close');
    closeBtn.type = 'button';
    closeBtn.textContent = '×';
    closeBtn.setAttribute('data-i18n-aria', 'spreadsheet.closeEditor');
    closeBtn.addEventListener('click', function () { self._closeModal(); });
    header.appendChild(title);
    header.appendChild(closeBtn);
    modal.appendChild(header);

    // Toolbar
    var toolbar = _el('div', 'spreadsheet-toolbar');
    var addColBtn = _el('button', 'spreadsheet-btn');
    addColBtn.type = 'button';
    addColBtn.setAttribute('data-i18n', 'spreadsheet.addCol');
    addColBtn.textContent = '+ 列';
    addColBtn.addEventListener('click', this.addColumn.bind(this));
    if (this.fixedHeaders) addColBtn.style.display = 'none';

    var addRowBtn = _el('button', 'spreadsheet-btn');
    addRowBtn.type = 'button';
    addRowBtn.setAttribute('data-i18n', 'spreadsheet.addRow');
    addRowBtn.textContent = '+ 行';
    addRowBtn.addEventListener('click', this.addRow.bind(this));

    var clearBtn = _el('button', 'spreadsheet-btn');
    clearBtn.type = 'button';
    clearBtn.setAttribute('data-i18n', 'spreadsheet.clear');
    clearBtn.textContent = '清除';
    clearBtn.addEventListener('click', this.clear.bind(this));

    var toggleBtn = _el('button', 'spreadsheet-btn spreadsheet-toggle');
    toggleBtn.type = 'button';
    toggleBtn.setAttribute('data-i18n', 'spreadsheet.textView');
    toggleBtn.textContent = '文本视图';
    toggleBtn.addEventListener('click', this._toggleView.bind(this));
    this._toggleBtn = toggleBtn;

    toolbar.appendChild(addColBtn);
    toolbar.appendChild(addRowBtn);
    toolbar.appendChild(clearBtn);
    toolbar.appendChild(toggleBtn);
    modal.appendChild(toolbar);

    // Table wrapper
    var wrap = _el('div', 'spreadsheet-wrap');
    this._tableEl = _el('table', 'spreadsheet-table');
    this._tableEl.addEventListener('paste', this._onPaste.bind(this));
    wrap.appendChild(this._tableEl);
    modal.appendChild(wrap);
    this._wrapEl = wrap;

    // Text view
    this._textViewEl = _el('textarea', 'spreadsheet-text-view');
    this._textViewEl.setAttribute('data-i18n-aria', 'spreadsheet.textViewLabel');
    this._textViewEl.style.display = 'none';
    this._textViewEl.rows = 12;
    this._textViewEl.spellcheck = false;
    this._textViewEl.addEventListener('input', this._onTextViewInput.bind(this));
    modal.appendChild(this._textViewEl);

    // Done button
    var footer = _el('div', 'spreadsheet-modal-footer');
    var doneBtn = _el('button', 'spreadsheet-btn spreadsheet-done-btn');
    doneBtn.type = 'button';
    doneBtn.setAttribute('data-i18n', 'spreadsheet.done');
    doneBtn.textContent = '完成';
    doneBtn.addEventListener('click', function () { self._closeModal(); });
    footer.appendChild(doneBtn);
    modal.appendChild(footer);

    overlay.appendChild(modal);
    document.body.appendChild(overlay);
    this._modalEl = overlay;
    this._modalContent = modal;

    // Apply i18n
    if (window.i18nModule && window.i18nModule.applyI18n) {
      window.i18nModule.applyI18n(overlay);
    }
    document.addEventListener('keydown', this._onModalKey.bind(this));
  };

  DataLabSpreadsheet.prototype._openModal = function () {
    this._opener = document.activeElement;
    if (!this._modalEl) {
      this._buildModal();
      this._render();
    }
    this._modalEl.classList.add('open');
    document.body.style.overflow = 'hidden';
    // Ensure table view is shown
    if (this._isTextView) {
      this._toggleView();
    }
    // Focus first data cell
    var firstTd = this._tableEl.querySelector('tbody td[contenteditable]');
    if (firstTd) setTimeout(function () { firstTd.focus(); }, 100);
    this._setGridTabStop(firstTd);
  };

  DataLabSpreadsheet.prototype._closeModal = function () {
    if (this._isTextView) {
      // Commit text view changes
      if (!this.loadFromText(this._textViewEl.value)) return;
    }
    this._modalEl.classList.remove('open');
    document.body.style.overflow = '';
    this._updatePreview();
    if (this._opener && this._opener.focus) this._opener.focus();
    this._opener = null;
  };

  DataLabSpreadsheet.prototype._focusables = function () {
    if (!this._modalContent) return [];
    var candidates = this._modalContent.querySelectorAll('button, textarea, [contenteditable="true"]');
    return Array.prototype.slice.call(candidates).filter(function (el) {
      for (var node = el; node; node = node.parentNode) if (node.style && node.style.display === 'none') return false;
      return el.getAttribute('tabindex') !== '-1' && !el.disabled;
    });
  };

  DataLabSpreadsheet.prototype._onModalKey = function (e) {
    if (!this._modalEl || !this._modalEl.classList.contains('open')) return;
    if (e.key === 'Escape') { e.preventDefault(); this._closeModal(); return; }
    if (e.key !== 'Tab') return;
    var items = this._focusables();
    if (!items.length) return;
    var next = DataLabSpreadsheet.nextFocusIndex(items.indexOf(document.activeElement), items.length, !!e.shiftKey);
    if (next >= 0) { e.preventDefault(); items[next].focus(); }
  };

  DataLabSpreadsheet.prototype._setGridTabStop = function (active) {
    if (!this._modalContent) return;
    this._modalContent.querySelectorAll('[contenteditable="true"]').forEach(function (el) {
      el.setAttribute('tabindex', el === active ? '0' : '-1');
    });
  };

  DataLabSpreadsheet.prototype._showNotice = function (key) {
    var root = this._modalContent || this.container;
    var notice = root.querySelector('.spreadsheet-notice');
    if (!notice) { notice = _el('div', 'spreadsheet-notice'); root.appendChild(notice); }
    notice.setAttribute('role', 'alert');
    notice.setAttribute('data-i18n', key);
    notice.textContent = window.i18nModule && window.i18nModule.t ? window.i18nModule.t(key) : key;
    notice.style.display = '';
  };

  DataLabSpreadsheet.prototype._clearNotice = function () {
    var notice = (this._modalContent || this.container).querySelector('.spreadsheet-notice');
    if (notice) { notice.style.display = 'none'; notice.textContent = ''; }
  };

  /* ------------------------------------------------------------------ */
  /*  Preview update                                                     */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._updatePreview = function () {
    // Summary text
    var dataRows = 0;
    for (var r = 0; r < this._rows.length; r++) {
      if (this._rows[r].some(function (v) { return v.trim() !== ''; })) dataRows++;
    }
    var cols = this._headers.length;
    this._previewSummary.textContent = dataRows + ' × ' + cols;

    // Mini table: show headers + first 2 data rows
    var mt = this._miniTable;
    mt.innerHTML = '';
    var thead = _el('thead');
    var htr = _el('tr');
    for (var c = 0; c < Math.min(cols, 6); c++) {
      var th = _el('th');
      th.textContent = this._headers[c] || '';
      htr.appendChild(th);
    }
    if (cols > 6) {
      var thMore = _el('th');
      thMore.textContent = '…';
      htr.appendChild(thMore);
    }
    thead.appendChild(htr);
    mt.appendChild(thead);

    var tbody = _el('tbody');
    var showRows = Math.min(dataRows, 2);
    var shown = 0;
    for (var r2 = 0; r2 < this._rows.length && shown < showRows; r2++) {
      if (!this._rows[r2].some(function (v) { return v.trim() !== ''; })) continue;
      var tr = _el('tr');
      for (var c2 = 0; c2 < Math.min(cols, 6); c2++) {
        var td = _el('td');
        var val = (this._rows[r2][c2] || '').trim();
        td.textContent = val.length > 12 ? val.substring(0, 10) + '…' : val;
        tr.appendChild(td);
      }
      if (cols > 6) {
        var tdMore = _el('td');
        tdMore.textContent = '…';
        tr.appendChild(tdMore);
      }
      tbody.appendChild(tr);
      shown++;
    }
    if (dataRows > 2) {
      var moreRow = _el('tr');
      var moreCell = _el('td');
      moreCell.colSpan = Math.min(cols, 6) + (cols > 6 ? 1 : 0);
      moreCell.className = 'spreadsheet-more-hint';
      moreCell.textContent = '… ' + (dataRows - 2) + ' more rows';
      moreRow.appendChild(moreCell);
      tbody.appendChild(moreRow);
    }
    mt.appendChild(tbody);
  };

  /* ------------------------------------------------------------------ */
  /*  Data loading                                                       */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype.loadFromText = function (text) {
    var limit = DataLabSpreadsheet.checkPasteLimits(text, DataLabSpreadsheet.PASTE_LIMITS);
    if (limit) { this._showNotice(_pasteNoticeKey(limit.reason)); return false; }
    this._clearNotice();
    text = (text || '').trim();
    if (!text) {
      this._headers = [];
      this._rows = [];
      if (this.fixedHeaders) this._headers = this.fixedHeaders.slice();
      this._ensureMinSize();
      this._render();
      return true;
    }

    var lines = text.split(/\r?\n/).filter(function (l) { return l.trim() !== ''; });
    if (!lines.length) { this._ensureMinSize(); this._render(); return true; }
    var delim = _detectDelimiter(lines[0]);

    if (this.fixedHeaders) {
      this._headers = this.fixedHeaders.slice();
      // All lines are data rows (no header line to skip)
      this._rows = [];
      for (var i = 0; i < lines.length; i++) {
        this._rows.push(_splitLine(lines[i], delim));
      }
    } else {
      this._headers = _splitLine(lines[0], delim);
      this._rows = [];
      for (var j = 1; j < lines.length; j++) {
        this._rows.push(_splitLine(lines[j], delim));
      }
    }
    while (this._rows.length < this.minRows) {
      var extra = [];
      for (var ec = 0; ec < this._headers.length; ec++) extra.push('');
      this._rows.push(extra);
    }
    var dataCols = this._headers.length;
    for (var dr = 0; dr < this._rows.length; dr++) {
      dataCols = Math.max(dataCols, this._rows[dr].length);
    }
    while (!this.fixedHeaders && this._headers.length < dataCols) {
      var labelIndex = this._headers.length;
      var label = String.fromCharCode(65 + labelIndex % 26);
      if (labelIndex >= 26) label = String.fromCharCode(64 + Math.floor(labelIndex / 26)) + label;
      this._headers.push(label);
    }
    for (var rr = 0; rr < this._rows.length; rr++) {
      while (this._rows[rr].length < this._headers.length) this._rows[rr].push('');
    }
    if (!this._modalEl || !this._modalEl.classList.contains('open')) this._ensureMinSize();
    this._render();
    return true;
  };

  /* ------------------------------------------------------------------ */
  /*  Rendering                                                          */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._render = function () {
    // Update preview always
    this._updatePreview();
    this._sync();

    // If modal not built yet, skip table render
    if (!this._tableEl) return;

    var table = this._tableEl;
    table.innerHTML = '';
    var cols = this._headers.length;

    // Header row
    var thead = _el('thead');
    var htr = _el('tr');
    var th0 = _el('th', 'row-num');
    th0.textContent = '#';
    htr.appendChild(th0);
    for (var c = 0; c < cols; c++) {
      var th = _el('th');
      var isFixed = this.fixedHeaders && c < this.fixedHeaders.length;
      th.contentEditable = isFixed ? 'false' : 'true';
      th.textContent = this._headers[c] || '';
      th.dataset.col = c;
      if (!isFixed) {
        th.addEventListener('input', this._onHeaderInput.bind(this, c));
        th.addEventListener('keydown', this._onCellKey.bind(this));
      }
      htr.appendChild(th);
    }
    thead.appendChild(htr);
    table.appendChild(thead);

    // Data rows
    var tbody = _el('tbody');
    for (var r = 0; r < this._rows.length; r++) {
      var tr = _el('tr');
      var rn = _el('td', 'row-num');
      rn.textContent = r + 1;
      tr.appendChild(rn);
      for (var c2 = 0; c2 < cols; c2++) {
        var td = _el('td');
        td.contentEditable = 'true';
        td.textContent = (this._rows[r] && this._rows[r][c2]) || '';
        td.dataset.row = r;
        td.dataset.col = c2;
        td.addEventListener('input', this._onCellInput.bind(this, r, c2));
        td.addEventListener('keydown', this._onCellKey.bind(this));
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
  };

  /* ------------------------------------------------------------------ */
  /*  Serialisation                                                      */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype.serialize = function () {
    var lines = [];
    lines.push(this._headers.join('\t'));
    for (var r = 0; r < this._rows.length; r++) {
      var row = this._rows[r];
      var hasContent = row.some(function (v) { return v.trim() !== ''; });
      if (hasContent) {
        lines.push(row.join('\t'));
      }
    }
    return lines.join('\n');
  };

  DataLabSpreadsheet.prototype._sync = function () {
    var text = this.serialize();
    this._hiddenEl.value = text;
    this._hiddenEl._datalabSpreadsheet = this;
    if (typeof Event === 'function' && this._hiddenEl.dispatchEvent) this._hiddenEl.dispatchEvent(new Event('input', {bubbles: true}));
    if (this._textViewEl) this._textViewEl.value = text;
    if (this.onSync) this.onSync(text);
  };

  /* ------------------------------------------------------------------ */
  /*  Add / remove                                                       */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype.addColumn = function () {
    var idx = this._headers.length;
    var letter = String.fromCharCode(65 + idx % 26);
    if (idx >= 26) letter = String.fromCharCode(64 + Math.floor(idx / 26)) + letter;
    this._headers.push(letter);
    for (var r = 0; r < this._rows.length; r++) {
      this._rows[r].push('');
    }
    this._render();
  };

  DataLabSpreadsheet.prototype.addRow = function () {
    var row = [];
    for (var c = 0; c < this._headers.length; c++) row.push('');
    this._rows.push(row);
    this._render();
  };

  DataLabSpreadsheet.prototype.clear = function () {
    var hasData = this._rows.some(function (row) { return row.some(function (v) { return v.trim() !== ''; }); });
    if (hasData && !window.confirm(window.i18nModule && window.i18nModule.t ? window.i18nModule.t('spreadsheet.clearConfirm') : 'Clear data?')) return;
    this._clearNotice();
    this._headers = [];
    this._rows = [];
    if (this.fixedHeaders) this._headers = this.fixedHeaders.slice();
    this._ensureMinSize();
    this._render();
  };

  /* ------------------------------------------------------------------ */
  /*  Paste handler                                                      */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._onPaste = function (e) {
    var text = (e.clipboardData || window.clipboardData).getData('text');
    if (!text) return;
    var limit = DataLabSpreadsheet.checkPasteLimits(text, DataLabSpreadsheet.PASTE_LIMITS);
    if (limit) { e.preventDefault(); this._showNotice(_pasteNoticeKey(limit.reason)); return; }
    this._clearNotice();

    var lines = text.split(/\r?\n/).filter(function (l) { return l.trim() !== ''; });
    if (lines.length <= 1 && !_looksTabular(text)) return;

    e.preventDefault();

    if (lines.length >= 2) {
      var pastedRow = parseInt((e.target || {}).dataset && e.target.dataset.row, 10);
      var pastedCol = parseInt((e.target || {}).dataset && e.target.dataset.col, 10);
      this.loadFromText(text);
      if (!isNaN(pastedRow)) {
        var pastedTr = this._tableEl.querySelector('tbody').rows[pastedRow];
        var pastedCell = pastedTr && pastedTr.children[pastedCol + 1];
        if (pastedCell) { this._setGridTabStop(pastedCell); pastedCell.focus(); }
      }
      return;
    }

    var ds = (e.target || {}).dataset || {};
    var isHeader = !('row' in ds);
    var startCol = parseInt(ds.col, 10) || 0;
    var delim = _detectDelimiter(lines[0]);
    var vals = _splitLine(lines[0], delim);
    if (startCol + vals.length > DataLabSpreadsheet.PASTE_LIMITS.maxCols) {
      this._showNotice('spreadsheet.pasteTooManyColumns');
      return;
    }

    if (isHeader) {
      for (var h = 0; h < vals.length; h++) {
        var hc = startCol + h;
        while (hc >= this._headers.length) this.addColumn();
        this._headers[hc] = vals[h];
      }
    } else {
      var startRow = parseInt(ds.row, 10) || 0;
      while (startRow >= this._rows.length) {
        var newRow = [];
        for (var k = 0; k < this._headers.length; k++) newRow.push('');
        this._rows.push(newRow);
      }
      for (var c = 0; c < vals.length; c++) {
        var targetC = startCol + c;
        while (targetC >= this._headers.length) this.addColumn();
        this._rows[startRow][targetC] = vals[c];
      }
    }
    this._render();
  };

  /* ------------------------------------------------------------------ */
  /*  Cell & header events                                               */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._onCellInput = function (r, c, e) {
    this._rows[r][c] = e.target.textContent;
    this._syncDebounced();
  };

  DataLabSpreadsheet.prototype._syncDebounced = function () {
    // Mark pending cell/header edits before the deferred serialization.
    if (typeof Event === 'function' && this._hiddenEl.dispatchEvent) this._hiddenEl.dispatchEvent(new Event('input', {bubbles: true}));
    clearTimeout(this._syncTimer);
    var self = this;
    this._syncTimer = setTimeout(function () { self._sync(); self._updatePreview(); }, 150);
  };

  DataLabSpreadsheet.prototype._onHeaderInput = function (c, e) {
    this._headers[c] = e.target.textContent.trim();
    this._syncDebounced();
  };

  DataLabSpreadsheet.prototype._onCellKey = function (e) {
    var td = e.target;
    var row = parseInt(td.dataset.row, 10);
    var col = parseInt(td.dataset.col, 10);
    var isHeader = isNaN(row);

    if (e.key === 'Tab') return;
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (isHeader) {
        var tbody = this._tableEl.querySelector('tbody');
        if (tbody && tbody.rows[0]) {
          var cell = tbody.rows[0].children[col + 1];
          if (cell) { this._setGridTabStop(cell); cell.focus(); }
        }
      } else {
        var nextTr = td.parentElement.nextElementSibling;
        if (nextTr) {
          var nextCell = nextTr.children[col + 1];
          if (nextCell) { this._setGridTabStop(nextCell); nextCell.focus(); }
        }
      }
    } else if (/^Arrow/.test(e.key) && !e.shiftKey) {
      var target = DataLabSpreadsheet.cellNavigationTarget(isHeader ? -1 : row, col, e.key, this._rows.length, this._headers.length, !this.fixedHeaders);
      if (target) {
        var section = target.row < 0 ? this._tableEl.querySelector('thead') : this._tableEl.querySelector('tbody');
        var tr = section.rows[target.row < 0 ? 0 : target.row];
        var cell = tr && tr.children[target.col + 1];
        if (!cell) return;
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          var selection = window.getSelection && window.getSelection();
          if (selection && selection.rangeCount) {
            var range = selection.getRangeAt(0);
            if ((e.key === 'ArrowLeft' && range.startOffset > 0) || (e.key === 'ArrowRight' && range.startOffset < td.textContent.length)) return;
          }
        }
        e.preventDefault(); this._setGridTabStop(cell); cell.focus();
      }
    }
  };

  /* ------------------------------------------------------------------ */
  /*  Text <-> Table toggle                                              */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._toggleView = function () {
    if (!this._isTextView) {
      this._isTextView = true;
      this._wrapEl.style.display = 'none';
      this._textViewEl.style.display = '';
      this._textViewEl.value = this.serialize();
      this._toggleBtn.setAttribute('data-i18n', 'spreadsheet.tableView');
      this._toggleBtn.textContent = '表格视图';
    } else {
      if (!this.loadFromText(this._textViewEl.value)) return;
      this._isTextView = false;
      this._wrapEl.style.display = '';
      this._textViewEl.style.display = 'none';
      this._toggleBtn.setAttribute('data-i18n', 'spreadsheet.textView');
      this._toggleBtn.textContent = '文本视图';
    }
    if (window.i18nModule && window.i18nModule.applyI18n) {
      window.i18nModule.applyI18n(this._toggleBtn);
    }
  };

  DataLabSpreadsheet.prototype._onTextViewInput = function () {
    var limit = DataLabSpreadsheet.checkPasteLimits(this._textViewEl.value, DataLabSpreadsheet.PASTE_LIMITS);
    if (limit) { this._showNotice(_pasteNoticeKey(limit.reason)); return; }
    this._clearNotice();
    this._hiddenEl.value = this._textViewEl.value;
    if (typeof Event === 'function' && this._hiddenEl.dispatchEvent) this._hiddenEl.dispatchEvent(new Event('input', {bubbles: true}));
  };

  /* ------------------------------------------------------------------ */
  /*  Helpers                                                            */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.prototype._ensureMinSize = function () {
    while (this._headers.length < this.minCols) {
      var idx = this._headers.length;
      this._headers.push(String.fromCharCode(65 + idx));
    }
    while (this._rows.length < this.minRows) {
      var row = [];
      for (var c = 0; c < this._headers.length; c++) row.push('');
      this._rows.push(row);
    }
    for (var r = 0; r < this._rows.length; r++) {
      while (this._rows[r].length < this._headers.length) {
        this._rows[r].push('');
      }
    }
  };

  function _el(tag, cls) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    return el;
  }

  function _detectDelimiter(line) {
    if (line.indexOf('\t') !== -1) return 'tab';
    if (line.indexOf(',') !== -1) return 'comma';
    return 'space';
  }

  function _splitLine(line, delim) {
    if (delim === 'tab') return line.split('\t');
    if (delim === 'comma') {
      return line.split(',').map(function (s) { return s.trim(); });
    }
    return line.trim().split(/\s+/);
  }

  function _looksTabular(text) {
    if (text.indexOf('\t') !== -1 || text.indexOf(',') !== -1) return true;
    return /  +\S/.test(text.trim());
  }

  /* ------------------------------------------------------------------ */
  /*  Export                                                              */
  /* ------------------------------------------------------------------ */

  DataLabSpreadsheet.PASTE_LIMITS = { maxChars: 1000000, maxRows: 10000, maxCols: 50, maxCells: 100000 };

  DataLabSpreadsheet.nextFocusIndex = function (current, total, shift) {
    if (total <= 0) return -1;
    if (current < 0) return shift ? total - 1 : 0;
    return (current + (shift ? total - 1 : 1)) % total;
  };

  DataLabSpreadsheet.cellNavigationTarget = function (row, col, key, rows, cols, editableHeader) {
    var nextRow = row, nextCol = col;
    if (key === 'ArrowLeft') nextCol--;
    else if (key === 'ArrowRight') nextCol++;
    else if (key === 'ArrowUp') nextRow--;
    else if (key === 'ArrowDown' || key === 'Enter') nextRow++;
    else return null;
    if (nextCol < 0 || nextCol >= cols || nextRow < -1 || nextRow >= rows || (nextRow === -1 && !editableHeader)) return null;
    return { row: nextRow, col: nextCol };
  };

  DataLabSpreadsheet.checkPasteLimits = function (text, limits) {
    text = String(text || '');
    limits = limits || DataLabSpreadsheet.PASTE_LIMITS;
    if (text.length > limits.maxChars) return { reason: 'chars', limit: limits.maxChars, actual: text.length };
    var lines = text.split(/\r?\n/).filter(function (line) { return line.trim() !== ''; });
    if (lines.length > limits.maxRows) return { reason: 'rows', limit: limits.maxRows, actual: lines.length };
    var maxCols = 0;
    for (var i = 0; i < lines.length; i++) {
      var cols = _splitLine(lines[i], _detectDelimiter(lines[i])).length;
      maxCols = Math.max(maxCols, cols);
    }
    if (maxCols > limits.maxCols) return { reason: 'cols', limit: limits.maxCols, actual: maxCols };
    var cells = lines.length * maxCols;
    if (cells > limits.maxCells) return { reason: 'cells', limit: limits.maxCells, actual: cells };
    return null;
  };

  function _pasteNoticeKey(reason) {
    return {
      chars: 'spreadsheet.pasteTooLarge',
      rows: 'spreadsheet.pasteTooManyRows',
      cols: 'spreadsheet.pasteTooManyColumns',
      cells: 'spreadsheet.pasteTooManyCells'
    }[reason];
  }

  window.DataLabSpreadsheet = DataLabSpreadsheet;
})();
