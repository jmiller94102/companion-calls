"""Same-origin bridge to the live_call page: the real voice call on the dashboard's own origin.

The dashboard starts voice.testing.live_call as a local child (dashboard/demo_call.py) that
listens on 127.0.0.1:<port>. This module makes that page reachable from the dashboard's own
address, so the person never opens port 8766:

- GET /call (alias /app/call): fetch the live_call page HTML from the child, rewrite any
  hard-coded ws://127.0.0.1:<port> / http://127.0.0.1:<port> to same-origin URLs, and add the
  dashboard's data-mode banner. With no call running it answers 404 with a small honest page.
- WebSocket /ws: transparent bidirectional proxy to the child's /ws (text and binary frames
  both ways, close codes forwarded, clean teardown on disconnect).

The live_call page's own JavaScript builds its socket from location.host, so it already works
through the proxy; the rewrite is a safety net for a page that hard-codes the port.

Live database reads (plain-code SQL, never any write from here except closing a call the
dashboard itself started and cancelled): the live resident, today's scheduled/in-progress
live call (same day rule as the live-mode Today block: the calendar day of the latest
scheduled live call in community local time, UTC-8), and the call's turns for the transcript.
"""
import asyncio
import datetime as dt
import urllib.error
import urllib.request

from fastapi import WebSocket
from fastapi.responses import HTMLResponse

from dashboard import demo_call, portfolio
from db import contract

try:  # websockets 13+: the asyncio client at its own path
    from websockets.asyncio.client import connect as ws_connect
except Exception:  # pragma: noqa - older websockets
    from websockets import connect as ws_connect

LOCAL_UTC_OFFSET_HOURS = portfolio.LOCAL_UTC_OFFSET_HOURS
PAGE_TIMEOUT_S = 5.0

NO_CALL_TITLE = "No call is running"
NO_CALL_TEXT = ("There is no live call running on this server. Start one from the dashboard "
                "(Call again) and this page will show it.")
BANNER_STYLE = ("font:600 .85rem system-ui;padding:.4rem .8rem;margin:0 0 1rem;"
                "background:#1f2937;color:#fff;border-radius:6px;display:inline-block")


def live_db_url(mode_url=None, mode=None):
    """The live (companion) database URL: the dashboard's own url in live mode, else the
    companion database on the configured server. Tests monkeypatch this."""
    current = mode if mode is not None else contract.data_mode()
    if str(current) == str(contract.DataSource.LIVE) and mode_url:
        return mode_url
    return contract.db_url(contract.LIVE_DB)


# ---------- live database reads (plain-code SQL) ----------

def live_resident(conn, resident_id):
    """The live resident row, or None."""
    return conn.execute(
        "select id, first_name, last_name, timezone from residents "
        "where id = %s and data_source = %s", [resident_id, contract.DataSource.LIVE]
    ).fetchone()


def _day_bounds(conn):
    """(day_start, day_end) UTC datetimes for "today": the calendar day of the latest
    scheduled live call in community local time (UTC-8), the live_today rule. None when there
    are no live calls at all."""
    row = conn.execute(
        "select max(scheduled_at) as at from calls where data_source = %s",
        [contract.DataSource.LIVE]).fetchone()
    as_of = row["at"] if row is not None else None
    if as_of is None:
        return None
    offset = dt.timedelta(hours=LOCAL_UTC_OFFSET_HOURS)
    day = as_of.astimezone(dt.timezone(-offset)).date()
    start = dt.datetime.combine(day, dt.time(), dt.UTC) + offset
    return start, start + dt.timedelta(days=1)


def today_scheduled_call(conn, resident_id):
    """This live resident's scheduled or in-progress live call today (in-progress first,
    else the latest scheduled), or None. Never creates a row."""
    bounds = _day_bounds(conn)
    if bounds is None:
        return None
    start, end = bounds
    return conn.execute(
        "select id, scheduled_at, status, duration_s from calls "
        "where resident_id = %s and data_source = %s and scheduled_at >= %s "
        "and scheduled_at < %s and status = any(%s) "
        "order by (status = %s) desc, scheduled_at desc, id desc limit 1",
        [resident_id, contract.DataSource.LIVE, start, end,
         [contract.CallStatus.SCHEDULED, contract.CallStatus.IN_PROGRESS],
         contract.CallStatus.IN_PROGRESS]).fetchone()


def call_row(conn, call_id):
    """The live call row's status and duration, or None."""
    return conn.execute(
        "select id, status, scheduled_at, duration_s, started_at, ended_at from calls "
        "where id = %s and data_source = %s", [call_id, contract.DataSource.LIVE]).fetchone()


def call_turns(conn, call_id):
    """The live call's stored turns as the contract's transcript items."""
    rows = conn.execute(
        "select turn_no, speaker, text, started_ms from turns where call_id = %s "
        "order by turn_no, id", [call_id]).fetchall()
    return [{"i": n, "speaker": str(t["speaker"]), "text": t["text"], "at_ms": t["started_ms"]}
            for n, t in enumerate(rows)]


# ---------- page fetch and rewrite ----------

def fetch_page(port, timeout=PAGE_TIMEOUT_S):
    """The live_call page HTML from the local child. Raises on any failure."""
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


_WS_EXPR = "(location.protocol==='https:'?'wss://':'ws://')+location.host"


def rewrite_page(html, port):
    """Rewrite a hard-coded local origin for the child's port to same-origin URLs: a quoted
    ws://127.0.0.1:<port> becomes a location.host expression (WebSocket needs an absolute
    scheme), any other ws://127.0.0.1:<port> the same expression, and
    http://127.0.0.1:<port> / http://localhost:<port> are stripped so paths stay relative."""
    for host in ("127.0.0.1", "localhost"):
        ws = f"ws://{host}:{port}"
        for quote in ("'", '"'):
            html = html.replace(f"{quote}{ws}{quote}", _WS_EXPR)
        html = html.replace(ws, _WS_EXPR)
        html = html.replace(f"http://{host}:{port}", "")
    return html


def banner_html(mode, banner):
    note = "real call page (live_call) served through this dashboard"
    return (f'<div id="companion-mode-banner" style="{BANNER_STYLE}">{banner}'
            f' &middot; {note}</div>\n')


def render_page(html, port, mode, banner):
    """The proxied page: same-origin URLs plus the dashboard's mode banner at the top."""
    html = rewrite_page(html, port)
    div = banner_html(mode, banner)
    if "<!doctype html>" in html.lower():
        head, _, rest = html.partition(">")
        return head + ">\n" + div + rest.lstrip("\n")
    return div + html


def no_call_page(mode, banner):
    return (f"<!doctype html><meta charset='utf-8'><title>{NO_CALL_TITLE}</title>"
            f"{banner_html(mode, banner)}<h2>{NO_CALL_TITLE}</h2><p>{NO_CALL_TEXT}</p>")


# ---------- websocket proxy ----------

async def proxy_socket(websocket: WebSocket, port):
    """Bidirectional proxy between the browser socket and the child's /ws on 127.0.0.1:port."""
    upstream_url = f"ws://127.0.0.1:{port}/ws"
    await websocket.accept()
    try:
        upstream = await ws_connect(upstream_url, max_size=None, open_timeout=5)
    except Exception:
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
        return

    async def client_to_upstream():
        try:
            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    await upstream.send(message["bytes"])
                elif message.get("text") is not None:
                    await upstream.send(message["text"])
        except Exception:
            pass

    async def upstream_to_client():
        try:
            async for message in upstream:
                if isinstance(message, bytes):
                    await websocket.send_bytes(message)
                else:
                    await websocket.send_text(message)
        except Exception:
            pass

    tasks = [asyncio.create_task(client_to_upstream()),
             asyncio.create_task(upstream_to_client())]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in pending:
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
    finally:
        code = getattr(upstream, "close_code", None) or 1000
        try:
            await upstream.close()
        except Exception:
            pass
        try:
            await websocket.close(code=code if code in (1000, 1001) else 1000)
        except Exception:
            pass


# ---------- routes ----------

def add_routes(app, mode, banner):
    """Register GET /call, GET /app/call and WebSocket /ws on the dashboard app. Call before
    the /app/{path:path} SPA catch-all so /app/call reaches this page."""

    @app.get("/call", include_in_schema=False)
    @app.get("/app/call", include_in_schema=False)
    def call_page():
        port = demo_call.current_port()
        if port is None:
            return HTMLResponse(no_call_page(mode, banner), status_code=404)
        try:
            html = fetch_page(port)
        except (urllib.error.URLError, OSError):
            return HTMLResponse(no_call_page(mode, banner), status_code=404)
        return HTMLResponse(render_page(html, port, mode, banner))

    @app.websocket("/ws")
    async def call_socket(websocket: WebSocket):
        port = demo_call.current_port()
        if port is None:
            await websocket.close(code=1011)
            return
        await proxy_socket(websocket, port)
