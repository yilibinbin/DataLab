# Deployment & Configuration

This page contains technical details for running DataLab Web, including Python/Flask setup and environment variables.

## Stack

- **Backend**: Flask (Python web framework)
- **Numerics**: mpmath (multi-precision floating point)
- **Frontend**: plain HTML + CSS + JavaScript
- **LaTeX engines**: pdflatex / xelatex

## Run Locally

### Requirements
- Python 3.8+
- Python dependencies (see `web_requirements.txt`)

### Steps

```bash
# 1. Enter the project directory
cd /path/to/data_extrapolation_source

# 2. Install dependencies
pip install -r web_requirements.txt

# 3. Start the server
python app_web/server.py
```

### Open in Browser

Visit: `http://127.0.0.1:8000`

### Environment Variables (optional)

```bash
# Bind address (default 127.0.0.1)
export DATALAB_HOST=0.0.0.0

# Port (default 8000)
export DATALAB_PORT=5000

# Enable debug (development only!)
export DATALAB_DEBUG=1
```

## Production Deployment

### Option 1: Gunicorn + Nginx

> Note: **Gunicorn is POSIX-only** (Linux/macOS). It will not run on native Windows because it depends on `fcntl`.

```bash
# 1. Install gunicorn
pip install gunicorn

# 2. Start gunicorn (4 workers, app-factory form)
gunicorn -w 4 -b 127.0.0.1:8000 'app_web.server:create_app()'

# 3. Configure nginx reverse proxy
# /etc/nginx/sites-available/datalab
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# 4. Restart nginx
sudo systemctl restart nginx
```

> **Multi-worker trade-offs (read before sizing `-w`).** Use multiple worker
> *processes*, not threads: mpmath's precision is process-global and serialized by
> a per-process lock (`app_web/blueprints/sse.py` `_MP_SERIAL_LOCK`), so each
> worker runs one fit at a time and concurrency across users comes only from
> having several workers. But two pieces of state are held per worker, in memory:
> - **SSE rate-limiter** (`_RATE_HISTORY` in `sse.py`): the DoS limit is enforced
>   *per worker*, so the effective budget is roughly `RATE_MAX_REQUESTS × workers`.
>   Size it accordingly, or enforce a strict global cap at the reverse proxy
>   (nginx `limit_req`).
> - **Collaboration session registry** (`app_web/blueprints/collaborate.py`): a
>   join-token minted on one worker is invisible to the others, so multi-worker
>   collaboration needs **sticky sessions**, and true horizontal scale needs a
>   **shared store (Redis)** — the `collab` extra in `pyproject.toml` already notes
>   Redis for this.

### Option 2: systemd Service

Create `/etc/systemd/system/datalab-web.service`:

```ini
[Unit]
Description=DataLab Web Application
After=network.target

[Service]
Type=notify
User=www-data
WorkingDirectory=/path/to/data_extrapolation_source
Environment="DATALAB_WEB_SECRET=your-secret-key-here"
Environment="DATALAB_HOST=127.0.0.1"
Environment="DATALAB_PORT=8000"
ExecStart=/usr/bin/gunicorn -w 4 -b 127.0.0.1:8000 'app_web.server:create_app()'
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable datalab-web
sudo systemctl start datalab-web
```

### Windows (native): Waitress

Gunicorn does not support Windows. Use Waitress instead:

```powershell
pip install waitress
waitress-serve --listen=192.168.85.1:8000 --threads=8 --call app_web.server:create_app
```

If you need multi-process workers on Windows, consider running the service in **WSL2/Docker** and using Gunicorn there.

## Built-in Docs (`/docs`)

The web app provides built-in docs via `/docs` and `/docs/<page>`:

- Documentation files are loaded **only** from `docs/web/` with a strict whitelist (prevents path traversal)
- File naming: `docs/web/<page>.<lang>.md` where `lang ∈ {zh,en}`
- Language selection priority:
  1) Query parameter `?lang=zh` or `?lang=en`
  2) Cookie `datalab_lang`
  3) Default `zh`
- If an English page is missing, an English placeholder page is shown (no fallback to Chinese)

## Configuration

### Required (production)

**`DATALAB_WEB_SECRET`** — Flask secret key
- Used for session signing and CSRF tokens
- Must be random and kept secret (at least 32 characters)
- Default `datalab-web-dev` is for development only

Generate a key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### Optional

| Variable | Default | Description |
|---------|---------|-------------|
| `DATALAB_HOST` | `127.0.0.1` | Bind address (`0.0.0.0` = all interfaces) |
| `DATALAB_PORT` | `8000` | Port |
| `PORT` | `8000` | Fallback port (cloud platforms) |
| `DATALAB_DEBUG` | `0` | Debug mode (`1` enables, production must be `0`) |
| `DATALAB_TRUST_PROXY_HEADERS` | `0` | Trust `X-Forwarded-*` headers via werkzeug `ProxyFix` (`1`/`true`/`yes`/`on` enables). Set **only** when behind a trusted reverse proxy — otherwise clients can spoof their IP and bypass the SSE rate limiter |
| `DATALAB_SSE_DISABLE_RATE_LIMIT` | unset | If set (any value), turns **off** the per-IP SSE rate limiter for the process. Development only — production deployments must not set this |
| `DATALAB_WEB_MAX_DPS` | `2000` | Maximum Web request precision in decimal digits; values above the core hard limit (`1000000`) are clamped |
| `DATALAB_WEB_MAX_MC_SAMPLES` | `200000` | Maximum Web Monte Carlo sample count; values above the core hard limit (`1000000`) are clamped |
| `DATALAB_WEB_MAX_MC_WORK` | `20000000` | Maximum Web Monte Carlo work, measured as rows × variables × samples; values above the core hard limit (`100000000`) are clamped |
| `DATALAB_LATEX_TIMEOUT` | `30` | Wall-clock timeout (seconds) for each LaTeX compilation subprocess |
| `DATALAB_LATEX_MAX_CPU` | `60` | CPU-time limit (seconds) per LaTeX subprocess (POSIX `RLIMIT_CPU`) |
| `DATALAB_LATEX_MAX_MEM` | `512` | Address-space limit (MB) per LaTeX subprocess (POSIX `RLIMIT_AS`) |
| `DATALAB_LATEX_MAX_FILE` | `50` | Max output file size (MB) per LaTeX subprocess (POSIX `RLIMIT_FSIZE`) |
| `DATALAB_LATEX_MAX_PROC` | unset (no limit) | Optional max processes per user for the LaTeX subprocess (POSIX `RLIMIT_NPROC`). The limit counts all of the user's processes, so a value below the user's current process count makes XeLaTeX/LuaLaTeX fail with "I can't write on file" |

### Collaboration Session Limits

Session creation is rate-limited per client IP. When capacity is reached, empty sessions are reclaimed first; sessions with online participants are never evicted. Adjust the defaults with:

| Variable | Default | Description |
|---|---:|---|
| `DATALAB_COLLAB_RATE_MAX_REQUESTS` | `10` | Session creations allowed per client IP in one rate window |
| `DATALAB_COLLAB_RATE_WINDOW_SECONDS` | `60` | Sliding-window duration in seconds |
| `DATALAB_COLLAB_MAX_LIVE_SESSIONS` | `1000` | Maximum live collaboration sessions per process |
| `DATALAB_COLLAB_ENABLE_RATE_LIMIT` | unset | Set to `1` in tests to enforce the limiter while `TESTING` is enabled |

## Security Notes

- Do not hard-code secrets into source code
- Use HTTPS in production
- Limit upload sizes (built-in validation exists)
- Keep LaTeX compilation sandboxed and time-limited

## Logs & Debugging

- Run with `DATALAB_DEBUG=1` in development only
- For systemd deployments, use `journalctl -u datalab-web -f`

## Optional real-time collaboration

Collaboration is disabled by default. Set `DATALAB_ENABLE_COLLAB=1` and use `create_app_with_socketio()` (returns an app/socketio pair), following the [collaboration guide](collaboration.en.md) to create a single-process WSGI entrypoint. Plain `create_app()` does not register collaboration. State lives in process memory and is lost on restart; do not reuse the ordinary multi-worker command. Multiple processes require a custom shared registry, sticky sessions and a Socket.IO message queue. With debug off the development entrypoint only permits loopback hosts; use a Socket.IO-capable production deployment and proxy for external access.
