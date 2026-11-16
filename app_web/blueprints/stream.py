"""Streaming form submissions, independent of the legacy fitting SSE protocol."""
import json
import logging
import queue
import threading

from flask import Blueprint, Response, abort, stream_with_context

from app_web._security_shim import csrf_protect
from app_web.progress import stage_reporting
from shared.cancellation import CoreJobCancelled, check_cancelled, external_cancellation_scope
from .page_execution import PAGE_VIEWS, compute_page, prepare_page, render_page

bp = Blueprint('stream', __name__)
_logger = logging.getLogger(__name__)
KEEP_ALIVE_SECONDS = 10


def _frame(event, payload):
    return f'event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


@bp.post('/api/run/<page>')
@csrf_protect
def run_page(page):
    if page not in PAGE_VIEWS:
        abort(404)
    job = prepare_page(page)
    cancelled = threading.Event()
    events = queue.Queue()

    def compute():
        with external_cancellation_scope(cancelled.is_set), stage_reporting(
            lambda name: events.put(('stage', {'stage': name}))
        ):
            try:
                check_cancelled()
                result = compute_page(job)
                check_cancelled()
                events.put(('complete', (result, None)))
            except CoreJobCancelled:
                pass
            except Exception as exc:
                events.put(('complete', (None, exc)))

    @stream_with_context
    def generate():
        try:
            if job.error or job.missing_message:
                yield _frame('result', {'html': render_page(job)})
                return
            worker = threading.Thread(target=compute, name='web-run-' + page, daemon=True)
            worker.start()
            yield _frame('queued', {})
            while True:
                try:
                    event, payload = events.get(timeout=KEEP_ALIVE_SECONDS)
                except queue.Empty:
                    yield ': keep-alive\n\n'
                    continue
                if event == 'complete':
                    yield _frame('stage', {'stage': 'rendering'})
                    result, error = payload
                    yield _frame('result', {'html': render_page(job, result, error)})
                    return
                yield _frame(event, payload)
        except (GeneratorExit, OSError):
            raise
        except Exception:
            _logger.exception('Web form stream failed')
            yield _frame('error', {'message': '进度连接失败，正在重新提交。 / Progress connection failed; resubmitting.'})
        finally:
            cancelled.set()

    return Response(generate(), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no',
    })
