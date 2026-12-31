"""L5b-6 — copy / PDF-preview failures must be visible and announced.

``app_web/static/js/feedback.js`` is executed with node inside a ``vm``
context that provides a minimal fake DOM (only the APIs the helper uses), so
the real failure branches run without a browser.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FEEDBACK_JS = ROOT / "app_web" / "static" / "js" / "feedback.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

_HARNESS = r"""
const fs = require('fs');
const vm = require('vm');
const [scriptPath, scenario] = process.argv.slice(-2);

class FakeElement {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.attributes = {};
    this.childNodes = [];
    this.parentNode = null;
    this.className = '';
    this.style = {};
    this._text = '';
  }
  get parentElement() { return this.parentNode; }
  get textContent() {
    return this.childNodes.length ? this.childNodes.map((c) => c.textContent).join('') : this._text;
  }
  set textContent(value) { this.childNodes = []; this._text = String(value); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return name in this.attributes ? this.attributes[name] : null; }
  removeAttribute(name) { delete this.attributes[name]; }
  appendChild(child) { return this.insertBefore(child, null); }
  insertBefore(child, ref) {
    if (child.parentNode) child.parentNode.removeChild(child);
    child.parentNode = this;
    const index = ref ? this.childNodes.indexOf(ref) : -1;
    if (index < 0) this.childNodes.push(child); else this.childNodes.splice(index, 0, child);
    return child;
  }
  removeChild(child) {
    this.childNodes.splice(this.childNodes.indexOf(child), 1);
    child.parentNode = null;
    return child;
  }
  get nextSibling() {
    if (!this.parentNode) return null;
    const siblings = this.parentNode.childNodes;
    return siblings[siblings.indexOf(this) + 1] || null;
  }
  get nextElementSibling() { return this.nextSibling; }
  matches(selector) {
    if (selector.startsWith('.')) return this.className.split(/\s+/).includes(selector.slice(1));
    return this.tagName === selector.toUpperCase();
  }
  querySelector(selector) {
    for (const child of this.childNodes) {
      if (child.matches(selector)) return child;
      const found = child.querySelector(selector);
      if (found) return found;
    }
    return null;
  }
}

function el(tag, className, text) {
  const node = new FakeElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const body = el('body');
const selections = [];
const warnings = [];
const sandbox = {
  document: { body, createElement: (tag) => el(tag) },
  navigator: {},
  console: { warn: (...args) => warnings.push(args.map(String).join(' ')) },
  setTimeout: (fn) => { fn(); return 0; },
  getSelection: () => ({ selectAllChildren: (node) => selections.push(node) }),
  i18nModule: { t: (key) => 'T[' + key + ']' },
  Promise,
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), sandbox);
const feedback = sandbox.DataLabFeedback;

function describe(node) {
  return node && {
    tag: node.tagName,
    role: node.getAttribute('role'),
    i18n: node.getAttribute('data-i18n'),
    className: node.className,
    text: node.textContent,
  };
}

function codeBlock() {
  const wrap = el('div', 'md-output');
  const pre = el('pre');
  const button = el('button', 'copy-btn', 'Copy');
  const code = el('code', '', '\\begin{tabular}');
  pre.appendChild(button);
  pre.appendChild(code);
  wrap.appendChild(pre);
  body.appendChild(wrap);
  return { wrap, pre, button, code };
}

async function settle() { for (let i = 0; i < 5; i++) await Promise.resolve(); }

async function main() {
  const out = {};
  if (scenario === 'copy-no-clipboard' || scenario === 'copy-rejected') {
    if (scenario === 'copy-rejected') {
      sandbox.navigator.clipboard = { writeText: () => Promise.reject(new Error('denied')) };
    }
    const { pre, button, code } = codeBlock();
    feedback.copyCode(button);
    await settle();
    out.notice = describe(pre.nextElementSibling);
    out.selectedCode = selections.length === 1 && selections[0] === code;
    out.buttonText = button.textContent;
    out.warned = warnings.length > 0;
  } else if (scenario === 'copy-success-after-failure') {
    const { pre, button } = codeBlock();
    feedback.copyCode(button);           // no clipboard → visible error
    await settle();
    const written = [];
    sandbox.navigator.clipboard = { writeText: (text) => { written.push(text); return Promise.resolve(); } };
    feedback.copyCode(button);
    await settle();
    out.written = written;
    out.noticeAfterSuccess = describe(pre.nextElementSibling);
    out.status = describe(body.childNodes.find((n) => n.getAttribute('role') === 'status'));
  } else if (scenario === 'pdf-failed') {
    const container = el('div', 'pdf-view');
    const frame = el('iframe', 'pdf-frame');
    const fallback = el('div', 'pdf-fallback', 'If preview is unavailable...');
    container.appendChild(frame);
    container.appendChild(fallback);
    body.appendChild(container);
    feedback.pdfPreviewFailed(container, new Error('atob failed'));
    out.frameDisplay = frame.style.display;
    out.notice = describe(fallback);
  }
  process.stdout.write(JSON.stringify(out));
}

main().catch((err) => { console.error(err && err.stack || String(err)); process.exit(1); });
"""


def _run(scenario: str) -> dict:
    assert FEEDBACK_JS.is_file(), "app_web/static/js/feedback.js is missing"
    completed = subprocess.run(
        [NODE, "-e", _HARNESS, "--", str(FEEDBACK_JS), scenario],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def test_feedback_js_parses():
    assert FEEDBACK_JS.is_file()
    completed = subprocess.run([NODE, "--check", str(FEEDBACK_JS)], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr


@pytest.mark.parametrize("scenario", ["copy-no-clipboard", "copy-rejected"])
def test_copy_failure_shows_a_visible_alert_and_selects_the_code(scenario):
    result = _run(scenario)
    assert result["notice"] == {
        "tag": "DIV",
        "role": "alert",
        "i18n": "feedback.copyFailed",
        "className": "flash error",
        "text": "T[feedback.copyFailed]",
    }
    # The code stays selected so Ctrl/⌘+C still works without the Clipboard API.
    assert result["selectedCode"] is True
    assert result["buttonText"] == "Copy"
    assert result["warned"] is True


def test_successful_copy_clears_the_error_and_is_announced():
    result = _run("copy-success-after-failure")
    assert result["written"] == ["\\begin{tabular}"]
    assert result["noticeAfterSuccess"] is None
    assert result["status"]["text"] == "T[btn.copied]"


def test_pdf_preview_failure_replaces_the_blank_frame_with_an_alert():
    result = _run("pdf-failed")
    assert result["frameDisplay"] == "none"
    assert result["notice"]["role"] == "alert"
    assert result["notice"]["i18n"] == "feedback.pdfPreviewFailed"
    assert result["notice"]["text"] == "T[feedback.pdfPreviewFailed]"
    assert "error" in result["notice"]["className"].split()
