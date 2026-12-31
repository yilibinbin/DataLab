/* Progressive multipart form submission over SSE; ordinary POST remains fallback. */
(function () {
  "use strict";

  function createParser(onEvent) {
    var buffer = "", event = "message", data = [];
    function line(text) {
      if (text === "") {
        if (data.length) onEvent(event, data.join("\n"));
        event = "message";
        data = [];
      } else if (text[0] !== ":") {
        var colon = text.indexOf(":"), field = colon < 0 ? text : text.slice(0, colon);
        var value = colon < 0 ? "" : text.slice(colon + 1).replace(/^ /, "");
        if (field === "event") event = value;
        if (field === "data") data.push(value);
      }
    }
    return { feed: function (chunk) {
      buffer += chunk;
      var index;
      while ((index = buffer.search(/[\r\n]/)) !== -1) {
        // A trailing CR may be the first half of a CRLF split across chunks.
        if (buffer[index] === "\r" && index === buffer.length - 1) break;
        var length = buffer[index] === "\r" && buffer[index + 1] === "\n" ? 2 : 1;
        var text = buffer.slice(0, index);
        buffer = buffer.slice(index + length);
        line(text);
      }
    }};
  }

  function formatElapsed(milliseconds) {
    var seconds = Math.max(0, Math.floor(milliseconds / 1000));
    return String(Math.floor(seconds / 60)).padStart(2, "0") + ":" + String(seconds % 60).padStart(2, "0");
  }

  var tasks = new WeakMap();
  function cancel(form, showMessage) {
    var task = tasks.get(form);
    if (task) task.cancel(showMessage);
  }

  async function start(form, submitter, restore) {
    var panel = document.getElementById("stream-progress");
    var stage = document.getElementById("stream-stage");
    var elapsed = document.getElementById("stream-elapsed");
    var cancelButton = document.getElementById("stream-cancel");
    var resubmitButton = document.getElementById("stream-resubmit");
    var controller, timer, finished = false, reader, accepted = false;
    function label(key) {
      stage.setAttribute("data-i18n", key);
      stage.textContent = window.i18nModule ? window.i18nModule.t(key) : key;
    }
    function finish() {
      finished = true;
      if (timer !== undefined) window.clearInterval(timer);
      tasks.delete(form);
      cancelButton.hidden = true;
      cancelButton.onclick = null;
      if (resubmitButton) {
        resubmitButton.hidden = true;
        resubmitButton.onclick = null;
      }
      restore();
    }
    function interrupted() {
      if (finished) return;
      finish();
      panel.hidden = false;
      label("stream.connectionLost");
      if (!resubmitButton) return;
      resubmitButton.hidden = false;
      resubmitButton.onclick = function () {
        panel.hidden = true;
        if (typeof form.requestSubmit === "function") form.requestSubmit(submitter || undefined);
        else HTMLFormElement.prototype.submit.call(form);
      };
    }
    function fallback() {
      if (finished) return;
      finish();
      if (controller) controller.abort();
      panel.hidden = true;
      delete form.dataset.streamEndpoint;
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit(submitter || undefined);
      } else {
        // Native submit() omits the clicked button; preserve its name/value.
        var hidden;
        if (submitter && submitter.name) {
          hidden = document.createElement("input");
          hidden.type = "hidden";
          hidden.name = submitter.name;
          hidden.value = submitter.value;
          form.appendChild(hidden);
        }
        try { HTMLFormElement.prototype.submit.call(form); }
        finally { if (hidden) hidden.remove(); }
      }
    }
    try {
      if (typeof ReadableStream === "undefined" || typeof AbortController === "undefined" || typeof fetch !== "function") {
        fallback();
        return;
      }
      var body = new FormData(form, submitter);
      controller = new AbortController();
      tasks.set(form, { cancel: function (showMessage) {
        if (finished) return;
        finish();
        controller.abort();
        if (showMessage) label("stream.cancelled");
        else panel.hidden = true;
      }});
      cancelButton.onclick = function () { cancel(form, true); };
      if (resubmitButton) resubmitButton.hidden = true;
      panel.hidden = false;
      cancelButton.hidden = false;
      label("stream.stage.queued");
      var started = Date.now();
      elapsed.textContent = formatElapsed(0);
      timer = window.setInterval(function () { elapsed.textContent = formatElapsed(Date.now() - started); }, 1000);
      var csrf = document.querySelector('meta[name="csrf-token"]');
      var endpoint = form.dataset.streamEndpoint;
      var language = new URLSearchParams(window.location.search).get("lang");
      if (language) endpoint += "?lang=" + encodeURIComponent(language);
      var response = await fetch(endpoint, {
        method: "POST", body: body, headers: {"X-CSRF-Token": csrf ? csrf.content : ""}, signal: controller.signal
      });
      if (finished) return;
      if (response.status !== 200 || !response.body || !response.body.getReader) throw new Error("Stream unavailable");
      reader = response.body.getReader();
      var decoder = new TextDecoder();
      var parser = createParser(function (event, data) {
        if (finished) return;
        var payload = JSON.parse(data);
        if (event === "error") { (accepted ? interrupted : fallback)(); return; }
        if (event === "queued") { accepted = true; label("stream.stage.queued"); }
        if (event === "stage" && ["computing", "latex", "plots", "pdf", "rendering"].indexOf(payload.stage) !== -1) {
          label("stream.stage." + payload.stage);
        }
        if (event === "result") {
          if (typeof payload.html !== "string") throw new Error("Missing result");
          finish();
          var teardown = window.DATALAB_PAGE_TEARDOWN || [];
          window.DATALAB_PAGE_TEARDOWN = [];
          teardown.forEach(function (cleanup) {
            try { cleanup(); } catch (error) { /* Keep replacement progressing. */ }
          });
          document.open();
          document.write(payload.html);
          document.close();
        }
      });
      while (!finished) {
        var chunk = await reader.read();
        if (finished) break;
        parser.feed(decoder.decode(chunk.value, {stream: !chunk.done}));
        if (chunk.done) break;
      }
      if (!finished) (accepted ? interrupted : fallback)();
    } catch (error) {
      if (!finished) (accepted ? interrupted : fallback)();
    } finally {
      if (reader) {
        try { await reader.cancel(); } catch (error) { /* Already aborted/disconnected. */ }
        reader.releaseLock();
      }
    }
  }

  window.DATALAB_STREAM = {createParser: createParser, formatElapsed: formatElapsed, start: start, cancel: cancel};
})();
