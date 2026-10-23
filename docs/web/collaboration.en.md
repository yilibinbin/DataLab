# Web real-time collaboration

Collaboration lets participants fill in the parameters and data of a calculation page together. Calculations still require each participant to submit locally. It is disabled by default: no `/collab` routes, controls or client scripts are registered. The vendored Socket.IO 4.8.4 client loads locally without a CDN.

## Enable

In a Web environment with `flask-socketio` available, set `DATALAB_ENABLE_COLLAB=1` (`true` and `yes` also work), and configure `DATALAB_WEB_SECRET`. For local use run `python app_web/server.py`; it defaults to `127.0.0.1:8000` and works without an interactive terminal. With collaboration enabled and debug off, this development entrypoint accepts only `127.0.0.1`, `localhost` or `::1`. Use a production WSGI deployment for external access.

Example: create `collab_wsgi.py` in the project root:

```python
from app_web.server import create_app_with_socketio
app, socketio = create_app_with_socketio()
```

In your configured Gunicorn threaded environment:

```bash
DATALAB_ENABLE_COLLAB=1 gunicorn -w 1 --threads 8 -b 127.0.0.1:8000 collab_wsgi:app
```

Inject `DATALAB_WEB_SECRET` through your process manager. WebSocket upgrades require `simple-websocket` and a reverse proxy forwarding Upgrade headers; HTTP long polling is available otherwise. Plain `create_app()` builds an application without collaboration even if the flag is set. Do not use the ordinary four-worker deployment command for collaboration.

The registry is **in process memory**, so this implementation requires **one process** (multiple threads are supported). Restarting loses all sessions. Sticky sessions or a message queue alone do not share this registry: a multi-process solution must also implement a shared state registry and configure sticky sessions and a Socket.IO message queue.

## Use

1. On a calculation page, click Collaborate, enter a display name and create a session.
2. Copy the share link to trusted participants. It contains `#collab=<session_id>.<token>`; the token is never a query parameter.
3. Open an invitation: the fragment is removed from the address bar. Enter a display name and click Join session. Existing shared values replace the corresponding local fields.
4. The dialog lists participants and announces joins/leaves. Form edits sync after about 300 ms. Pages use separate state keys within a session. Spreadsheet data, text, numbers, selects, checkboxes and hidden data fields sync; files, passwords and CSRF fields do not.
5. Leave explicitly or close the page to exit. Closing the dialog keeps collaboration active. Escape closes it and restores focus. Submit calculations independently.

## Privacy and limits

The token grants read/write access. Anyone holding the link can join and edit shared fields; share only with trusted people and use HTTPS. URL fragments are not sent in the page HTTP request. Credentials reach the same-origin server in Socket.IO messages or the `X-Collab-Token` header and are not saved to local storage. After refreshing, reopen the original share link to join again.

An empty session survives for a 15-minute idle TTL after its last participant leaves. Online sessions are not expired by idle sweeps. Empty sessions may be reclaimed sooner under capacity pressure. Session creation is rate-limited per IP; 429/503 responses are possible.

Patches are limited to 64 KiB, depth 6, with 512 KiB total shared state. Oversized data is rejected with a notice; share large datasets separately. Updates replace the top-level page state and contain a full snapshot of that page's form. Concurrent edits on one page can overwrite each other: the last snapshot accepted by the server wins. The server assigns a monotonic version when merging and broadcasts a `state_update` containing only state and version to every member, including the sender. It then sends the submitting client a `state_ack` bound to its `client_sequence` and the accepted version; connection identifiers are not broadcast. Clients discard stale versions and converge to the server state once edits settle. Older echoes preserve unsent local edits and later submissions still in flight; subsequent accepted submissions take effect at higher versions. There are no edit locks, conflict merging, persistence or undo history. Uploaded files and calculation results are not broadcast.

Before publication, the spreadsheet text view uses the same character, row, column and cell limits as table loading. Invalid drafts stay in the local text editor with the existing spreadsheet limit notice and leave the synchronized hidden field unchanged. Synchronization resumes when the draft is corrected.
