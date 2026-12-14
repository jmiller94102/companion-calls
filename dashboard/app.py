"""The dashboard shell: mode banner, /health and the page routes. C-dash builds the pages.

Run: python -m dashboard.app   (127.0.0.1:8000, or PORT)"""
import os
import pathlib
import subprocess
import uuid

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.templating import Jinja2Templates

from dashboard import queries
from db import contract

BANNERS = {contract.DataSource.FAKE: "FAKE DATA", contract.DataSource.SIM: "SIMULATED",
           contract.DataSource.LIVE: "LIVE"}
templates = Jinja2Templates(directory=pathlib.Path(__file__).parent / "templates")


def create_app() -> FastAPI:
    contract.assert_data_mode()  # first: refuse to start on the wrong database
    mode = contract.data_mode()
    url = contract.database_url()
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=contract.ROOT, capture_output=True,
                         text=True, check=True).stdout.strip()  # read once, at start-up
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def page(request, heading):
        return templates.TemplateResponse(request, "page.html", {
            "heading": heading, "mode": str(mode), "banner": BANNERS[mode],
            "db": contract.db_name(url)})

    @app.get("/health")
    def health():
        return {"git_sha": sha, "data_mode": str(mode),
                "schema_version": contract.SCHEMA_VERSION}

    @app.get("/")
    def home(request: Request):
        return page(request, "Companion calls")

    @app.get("/needs-a-person")
    def needs_a_person(request: Request):
        return page(request, "Needs a person")

    @app.get("/residents")
    def residents(request: Request):
        return page(request, "Residents")

    @app.get("/calls/{call_id}")
    def call_detail(request: Request, call_id: uuid.UUID):
        with contract.connect(url) as conn:
            if not queries.call(conn, contract.readable_sources(mode), call_id):
                raise HTTPException(404)
        return page(request, "Call detail")

    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
