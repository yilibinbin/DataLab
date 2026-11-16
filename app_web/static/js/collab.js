/** DataLab collaboration transport. Bearer tokens stay in memory. */
(function () {
  'use strict';
  var session = null;

  function notify(name, data) {
    window.dispatchEvent(new CustomEvent('collab:' + name, {detail: data}));
  }

  async function createSession() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    var response = await fetch('/collab/session', {
      method: 'POST', credentials: 'same-origin',
      headers: {'X-CSRF-Token': meta ? meta.content : ''}
    });
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
  }

  function leaveSession() {
    var previous = session;
    session = null;
    if (!previous) return Promise.resolve();
    if (previous.cancel) previous.cancel();
    return new Promise(function (resolve) {
      var timer;
      function finish() {
        clearTimeout(timer);
        previous.socket.disconnect();
        resolve();
      }
      timer = setTimeout(finish, 200);
      previous.socket.emit('leave', {session_id: previous.sessionId}, finish);
    });
  }

  function teardown() {
    var callbacks = window.DATALAB_PAGE_TEARDOWN || [];
    var index = callbacks.indexOf(teardown);
    if (index !== -1) callbacks.splice(index, 1);
    var previous = session;
    session = null;
    if (!previous) return;
    if (previous.cancel) previous.cancel();
    previous.socket.disconnect();
  }

  function joinSession(sessionId, joinToken, participant, onUpdate) {
    if (!sessionId || !joinToken || typeof window.io !== 'function') {
      return Promise.reject(new Error('协作连接不可用 / Collaboration unavailable'));
    }
    leaveSession();
    var socket = window.io('/collab', {transports: ['polling', 'websocket']});
    var current = {socket: socket, sessionId: sessionId, joinToken: joinToken,
      version: -1, ackVersion: -1, sent: 0, acknowledged: 0, buffered: null, state: null};
    session = current;
    return new Promise(function (resolve, reject) {
      var ready = false;
      var timer = setTimeout(function () { fail({code: 'connection_timeout'}); }, 10000);
      current.cancel = function () {
        clearTimeout(timer);
        if (!ready) reject({code: 'cancelled'});
      };
      function deliver() {
        if (current.buffered && current.acknowledged === current.sent && current.version >= current.ackVersion) {
          var latest = current.buffered;
          current.buffered = null;
          if (typeof onUpdate === 'function') onUpdate(latest.patch);
        }
      }
      function fail(error) {
        if (session !== current) return;
        if (Number.isSafeInteger(error.client_sequence)) {
          current.acknowledged = Math.max(current.acknowledged, error.client_sequence);
          current.buffered = current.state;
          deliver();
        }
        notify('error', error);
        if (!ready) {
          clearTimeout(timer);
          session = null;
          socket.disconnect();
          reject(error);
        }
      }
      socket.on('connect', function () {
        if (session !== current) return;
        current.sent = current.acknowledged = 0;
        current.ackVersion = -1;
        current.buffered = null;
        socket.emit('join', {
          session_id: sessionId, join_token: joinToken, participant: participant
        });
      });
      socket.on('session_state', function (data) {
        if (session !== current || data.session_id !== sessionId) return;
        if (!Number.isSafeInteger(data.version) || data.version < current.version) return;
        current.version = data.version;
        current.state = {patch: data.shared_state};
        ready = true;
        clearTimeout(timer);
        notify('session_state', data);
        resolve();
      });
      ['joined', 'left', 'state_update'].forEach(function (name) {
        socket.on(name, function (data) {
          if (session !== current) return;
          if (name !== 'state_update') { notify(name, data); return; }
          if (!Number.isSafeInteger(data.version)) return;
          if (data.version > current.version) {
            current.version = data.version;
            current.state = current.buffered = data;
            notify(name, data);
          }
          // Keep newer in-flight local input until its own server acceptance.
          deliver();
        });
      });
      socket.on('state_ack', function (data) {
        if (session !== current || !data ||
            !Number.isSafeInteger(data.version) ||
            !Number.isSafeInteger(data.client_sequence) ||
            data.client_sequence <= 0 || data.client_sequence > current.sent) return;
        current.ackVersion = Math.max(current.ackVersion, data.version);
        current.acknowledged = Math.max(current.acknowledged, data.client_sequence);
        deliver();
      });
      socket.on('error', fail);
      socket.on('connect_error', fail);
      socket.on('disconnect', function () {
        if (session === current) notify('disconnect', {});
      });
    });
  }

  function sendStateUpdate(patch) {
    if (!session || !session.socket.connected) throw new Error('协作连接已断开 / Collaboration disconnected');
    session.socket.emit('state_update', {
      session_id: session.sessionId, join_token: session.joinToken, patch: patch,
      client_sequence: ++session.sent
    });
  }

  window.DATALAB_PAGE_TEARDOWN = window.DATALAB_PAGE_TEARDOWN || [];
  window.DATALAB_PAGE_TEARDOWN.push(teardown);
  window.DATALAB_COLLAB = {
    createSession: createSession, joinSession: joinSession, leaveSession: leaveSession, teardown: teardown,
    sendStateUpdate: sendStateUpdate,
    currentSessionId: function () { return session ? session.sessionId : null; }
  };
})();
