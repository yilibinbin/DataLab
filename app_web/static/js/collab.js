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

  function joinSession(sessionId, joinToken, participant, onUpdate) {
    if (!sessionId || !joinToken || typeof window.io !== 'function') {
      return Promise.reject(new Error('协作连接不可用 / Collaboration unavailable'));
    }
    leaveSession();
    var socket = window.io('/collab', {transports: ['polling', 'websocket']});
    var current = {socket: socket, sessionId: sessionId, joinToken: joinToken};
    session = current;
    return new Promise(function (resolve, reject) {
      var ready = false;
      var timer = setTimeout(function () { fail({code: 'connection_timeout'}); }, 10000);
      current.cancel = function () {
        clearTimeout(timer);
        if (!ready) reject({code: 'cancelled'});
      };
      function fail(error) {
        if (session !== current) return;
        notify('error', error);
        if (!ready) {
          clearTimeout(timer);
          session = null;
          socket.disconnect();
          reject(error);
        }
      }
      socket.on('connect', function () {
        if (session === current) socket.emit('join', {
          session_id: sessionId, join_token: joinToken, participant: participant
        });
      });
      socket.on('session_state', function (data) {
        if (session !== current || data.session_id !== sessionId) return;
        ready = true;
        clearTimeout(timer);
        notify('session_state', data);
        resolve();
      });
      ['joined', 'left', 'state_update'].forEach(function (name) {
        socket.on(name, function (data) {
          if (session !== current) return;
          notify(name, data);
          if (name === 'state_update' && typeof onUpdate === 'function') onUpdate(data.patch);
        });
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
      session_id: session.sessionId, join_token: session.joinToken, patch: patch
    });
  }

  window.DATALAB_COLLAB = {
    createSession: createSession, joinSession: joinSession, leaveSession: leaveSession,
    sendStateUpdate: sendStateUpdate,
    currentSessionId: function () { return session ? session.sessionId : null; }
  };
})();
