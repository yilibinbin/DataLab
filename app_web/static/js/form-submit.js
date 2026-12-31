/*
 * Double-submit guard for the compute forms (P1-10).
 *
 * The extrapolation / statistics / fitting forms POST and can take seconds to
 * compute server-side. With no feedback the user may click the submit button
 * repeatedly, firing duplicate jobs and leaving them unsure anything happened.
 *
 * On submit: disable the primary submit button, mark it aria-busy, and swap its
 * label to a localized "processing" string. The browser still submits the form
 * normally, or delegates marked forms to the streaming progress controller.
 * On pageshow (including bfcache back-navigation) the button is restored so a
 * user returning to a cached form is not left with a permanently disabled button.
 */
(function () {
  "use strict";

  function processingLabel() {
    var lang = "zh";
    try {
      if (window.i18nModule && typeof window.i18nModule.getLang === "function") {
        lang = window.i18nModule.getLang();
      } else if (document.documentElement.lang) {
        lang = document.documentElement.lang.indexOf("en") === 0 ? "en" : "zh";
      }
    } catch (e) {
      lang = "zh";
    }
    return lang === "en" ? "Processing…" : "处理中…";
  }

  function restore(button) {
    if (!button) return;
    button.disabled = false;
    button.removeAttribute("aria-busy");
    if (button.dataset.originalLabel !== undefined) {
      button.textContent = button.dataset.originalLabel;
      delete button.dataset.originalLabel;
    }
  }

  var restorers = new WeakMap();
  function wire(form) {
    var busy = false, timer, activeButton;
    function release() {
      busy = false;
      window.clearTimeout(timer);
      restore(activeButton);
    }
    restorers.set(form, release);
    form.addEventListener("submit", function (event) {
      if (event.defaultPrevented) return;
      if (busy) { event.preventDefault(); return; }
      var button = event.submitter || form.querySelector('button[type="submit"], input[type="submit"]');
      if (!button || button.disabled) return;
      // Grid edits serialize on a short debounce; capture the current grid now.
      form.querySelectorAll("textarea").forEach(function (field) {
        var sheet = field._datalabSpreadsheet;
        if (sheet && !sheet._isTextView) field.value = sheet.serialize();
      });
      busy = true;
      activeButton = button;
      button.dataset.originalLabel = button.textContent;
      button.setAttribute("aria-busy", "true");
      button.textContent = processingLabel();
      // Disable after the current event loop turn so the button's value is still
      // included in the submitted form data (a disabled control is not sent).
      timer = window.setTimeout(function () {
        if (busy) button.disabled = true;
      }, 0);
      if (form.dataset.streamEndpoint && window.DATALAB_STREAM) {
        event.preventDefault();
        window.DATALAB_STREAM.start(form, event.submitter, release);
      }
    });
  }

  function init() {
    var forms = document.querySelectorAll('form[method="post"]');
    for (var i = 0; i < forms.length; i++) {
      wire(forms[i]);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  // Restore submit buttons when the page is shown from the bfcache after a
  // back-navigation, so a returning user gets a usable form again.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    document.querySelectorAll('form[method="post"]').forEach(function (form) {
      if (window.DATALAB_STREAM) window.DATALAB_STREAM.cancel(form, false);
      var release = restorers.get(form);
      if (release) release();
    });
    var buttons = document.querySelectorAll(
      'form[method="post"] button[type="submit"], form[method="post"] input[type="submit"]'
    );
    for (var i = 0; i < buttons.length; i++) {
      restore(buttons[i]);
    }
  });
})();
