"""The dashboard: banner, /health, needs-a-person, residents, call detail, trends, alerts, family, missions
and ratings agreement.

Run: python -m dashboard.app   (127.0.0.1:8000, or PORT)"""
import os
import pathlib
import subprocess
import urllib.parse
import uuid
import zoneinfo

import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from dashboard import (actions, api_v2, crm, demo_call, demo_session, family, live,
                       live_call_proxy, panels, portfolio, queries, sim)
from db import contract

BANNERS = {contract.DataSource.FAKE: "FAKE DATA", contract.DataSource.SIM: "SIMULATED",
           contract.DataSource.LIVE: "LIVE"}
# A refused or failed request is still a page, so the banner is always there.
NOT_FOUND = ("Not found", "There is no such page or record.")
NOT_ALLOWED = ("Not allowed", "That request is not allowed.")
FAILED = ("Something went wrong", "That did not work. Try again shortly.")
UNREADABLE = ("Something went wrong", "Cannot read the database. Try again shortly.")
REFUSALS = {403: NOT_ALLOWED, 404: NOT_FOUND, 405: NOT_ALLOWED, 422: NOT_FOUND}
templates = Jinja2Templates(directory=pathlib.Path(__file__).parent / "templates")


def local(at, timezone):
    """A stored UTC time, in the resident's timezone."""
    return at.astimezone(zoneinfo.ZoneInfo(timezone or "UTC")).strftime("%Y-%m-%d %H:%M")


templates.env.filters["local"] = local
# Templates compare against the contract's enums, never against a retyped string.
templates.env.globals.update({e.__name__: e for e in (
    contract.AlertLevel, contract.AlertStatus, contract.CallStatus, contract.CloseReason,
    contract.DataSource, contract.FlagStatus, contract.Speaker, contract.UpdateMode)})


def resident_rows(conn, sources):
    """One entry per resident; every number is counted here, in code."""
    return crm.resident_rows(conn, sources)


V2_STATIC = pathlib.Path(__file__).parent / "v2_static"


def add_v2_routes(app: FastAPI) -> None:
    """Serve the redesigned React dashboard at /app/ from the built static files in
    dashboard/v2_static (source in dashboard/web). Additive: existing pages stay at /."""
    index = V2_STATIC / "index.html"
    assets = V2_STATIC / "assets"
    if not index.exists():
        return
    root = V2_STATIC.resolve()
    if assets.is_dir():
        app.mount("/app/assets", StaticFiles(directory=assets), name="v2-assets")

    @app.get("/app", include_in_schema=False)
    @app.get("/app/{path:path}", include_in_schema=False)
    def v2_app(path: str = ""):
        if path:
            candidate = (root / path).resolve()
            if candidate.is_file() and root in candidate.parents:
                return FileResponse(candidate)
        return FileResponse(index)  # client-side routes (/app/residents/...) all boot the app


def create_app() -> FastAPI:
    contract.assert_data_mode()  # first: refuse to start on the wrong database
    mode = contract.data_mode()
    url = contract.database_url()
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=contract.ROOT, capture_output=True,
                         text=True, check=True).stdout.strip()  # read once, at start-up
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def page(request, heading, template="page.html", status=200, shell="plain", **data):
        path = request.url.path
        active = "/residents" if path.startswith("/residents/") else path
        return templates.TemplateResponse(request, template, {
            "heading": heading, "mode": str(mode), "banner": BANNERS[mode],
            "db": contract.db_name(url), "shell": shell, "active": active, **data},
            status_code=status)

    def sources():
        return contract.readable_sources(mode)

    def refused(request, status, words):
        if request.url.path.startswith("/api/"):
            # the JSON API answers a refusal in JSON, still naming the data mode
            return JSONResponse(status_code=status, content={
                "error": words[0].lower().replace(" ", "_"), "detail": words[1],
                "data_mode": str(mode), "sources": list(sources())})
        return page(request, words[0], "error.html", status, message=words[1])

    @app.exception_handler(StarletteHTTPException)
    def http_error(request: Request, error: StarletteHTTPException):
        return refused(request, error.status_code, REFUSALS.get(error.status_code, FAILED))

    @app.exception_handler(RequestValidationError)
    def bad_address(request: Request, error: RequestValidationError):
        return refused(request, 422, REFUSALS[422])

    @app.exception_handler(Exception)
    def crashed(request: Request, error: Exception):
        return refused(request, 500, FAILED)

    @app.exception_handler(psycopg.Error)
    def database_error(request: Request, error: psycopg.Error):
        print(f"database error: {type(error).__name__}", flush=True)  # never the message
        return refused(request, 503, UNREADABLE)

    panels.add_routes(app, page, url, sources)
    family.add_routes(app, page, url, sources)
    sim.add_routes(app, page, url, sources)
    live.add_routes(app, page, url, sources)
    api_v2.add_routes(app, url, sources, mode)  # read-only JSON for the redesigned frontend
    live_call_proxy.add_routes(app, mode, BANNERS[mode])  # GET /call, /app/call, WS /ws
    add_v2_routes(app)  # redesigned React dashboard at /app/
    portfolio.add_routes(app, url, sources, mode)  # /api/v2/portfolio: the All Residents view
    demo_session.add_routes(app, url, sources, mode)  # /api/v2/demo/*: the "Call again" demo

    @app.get("/health")
    def health():
        return {"git_sha": sha, "data_mode": str(mode),
                "schema_version": contract.SCHEMA_VERSION}

    @app.get("/")
    def home(request: Request):
        with contract.connect(url) as conn:
            found = crm.overview(conn, sources())
        return page(request, "Companion calls", "home.html", shell="app", **found)

    @app.get("/mission-feedback")
    def mission_feedback(request: Request):
        with contract.connect(url) as conn:
            found = crm.mission_feedback(conn, sources())
        return page(request, "Mission feedback", "mission_feedback.html", shell="app", **found)

    @app.get("/needs-a-person")
    def needs_a_person(request: Request):
        with contract.connect(url) as conn:
            alerts = queries.needs_alerts(conn, sources())
            flags = queries.new_flags(conn, sources())
        return page(request, "Needs a person", "needs.html", shell="app", alerts=alerts,
                    flags=flags)

    @app.post("/alerts/{alert_id}/acknowledge")
    def acknowledge(request: Request, alert_id: uuid.UUID):
        origin = request.headers.get("origin")  # a form on someone else's page sends theirs
        if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403)
        with contract.connect(url) as conn:
            if not actions.acknowledge(conn, sources(), alert_id):
                raise HTTPException(404)
        return RedirectResponse("/needs-a-person", status_code=303)

    @app.post("/flags/{flag_id}/dismiss")
    def dismiss_flag(request: Request, flag_id: uuid.UUID):
        origin = request.headers.get("origin")  # a form on someone else's page sends theirs
        if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403)
        with contract.connect(url) as conn:
            if not actions.dismiss_flag(conn, sources(), flag_id):
                raise HTTPException(404)
        return RedirectResponse("/needs-a-person", status_code=303)

    @app.post("/alerts/{alert_id}/close")
    async def close_alert(request: Request, alert_id: uuid.UUID):
        origin = request.headers.get("origin")  # a form on someone else's page sends theirs
        if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403)
        body = (await request.body()).decode("utf-8", "replace")
        reason = urllib.parse.parse_qs(body, keep_blank_values=True).get(
            "close_reason", [""])[0]
        if reason not in {str(r) for r in contract.CloseReason}:
            raise HTTPException(400)
        with contract.connect(url) as conn:
            if not actions.close_alert(conn, sources(), alert_id, reason):
                raise HTTPException(404)
        return RedirectResponse("/needs-a-person", status_code=303)

    @app.get("/residents")
    def residents(request: Request):
        with contract.connect(url) as conn:
            rows = resident_rows(conn, sources())
        return page(request, "Residents", "residents.html", shell="app", rows=rows)

    @app.get("/residents/{resident_id}")
    def resident_account(request: Request, resident_id: uuid.UUID):
        with contract.connect(url) as conn:
            found = crm.account(conn, sources(), resident_id)
            demo = demo_call.panel(conn, mode, resident_id)
        if not found:
            raise HTTPException(404)
        return page(request, found["account"]["name"], "account.html", shell="app",
                    heading_testid="account-name", demo=demo, **found)

    @app.post("/residents/{resident_id}/demo-call")
    async def start_demo_call(request: Request, resident_id: uuid.UUID):
        origin = request.headers.get("origin")  # a form on someone else's page sends theirs
        if origin and urllib.parse.urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(403)
        if not demo_call.allowed(mode):
            raise HTTPException(404)
        body = (await request.body()).decode("utf-8", "replace")
        raw = urllib.parse.parse_qs(body, keep_blank_values=True).get("call_id", [""])[0]
        try:
            call_id = uuid.UUID(raw)
        except ValueError:
            raise HTTPException(400)
        with contract.connect(url) as conn:
            if not demo_call.live_call(conn, resident_id, call_id):
                raise HTTPException(404)
        demo_call.start(resident_id, call_id)
        return RedirectResponse(f"/residents/{resident_id}#demo-call", status_code=303)

    @app.get("/calls/{call_id}")
    def call_detail(request: Request, call_id: uuid.UUID):
        with contract.connect(url) as conn:
            call = queries.call(conn, sources(), call_id)
            if not call:
                raise HTTPException(404)
            turns = queries.turns(conn, sources(), call_id)
            reviews = queries.reviews(conn, sources(), call_id)
            marks = queries.marks(conn, sources(), call_id)
            visuals = crm.call_visuals(conn, sources(), call_id, reviews)
        return page(request, "Call detail", "call.html", shell="app", call=call, turns=turns,
                    reviews=reviews, marks=marks, visuals=visuals)

    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
