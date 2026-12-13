"""Authenticated single-owner ASGI application."""
import argparse
from contextlib import asynccontextmanager
import hmac
import hashlib
import os
from pathlib import Path
import re
import secrets
import threading
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
import uvicorn

import agents
import jobs

WEB = Path(__file__).parent / "web"
API = "/api/v1"
ASSETS = {"/": ("index.html", "text/html"), "/logo.svg": ("logo.svg", "image/svg+xml"),
          "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript")}


class Intake(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]*\.html$", max_length=75)
    mode: Literal["review", "ranked", "local", "worker"]
    html: str = Field(min_length=1, max_length=100000)

    @field_validator("html")
    @classmethod
    def validate_source(cls, text):
        if not text.strip() or "\x00" in text or "<" not in text or re.search(r"\r(?!\n)", text):
            raise ValueError("Use HTML with LF or CRLF line endings.")
        text.encode()
        return text


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=40)


class Summary(BaseModel):
    id: str
    name: str
    created: str
    status: Literal["queued", "running", "waiting", "cancelled", "failed", "review", "approved"]
    mode: Literal["local", "worker", "review", "ranked"]


class ModelInfo(BaseModel):
    name: str
    ready: bool


class Listing(BaseModel):
    runs: list[Summary]
    model: ModelInfo


class Evidence(BaseModel):
    id: str
    text: str
    title: str
    url: str = Field(pattern=r"^https://www\.w3\.org/WAI/")
    score: float = Field(ge=0)


class Finding(BaseModel):
    id: str
    kind: str
    line: int
    snippet: str
    issue: str
    candidates: list[str]
    origins: dict[str, str]
    evidence: list[Evidence]
    proposal: str
    reason: str
    verified: bool
    before: str
    after: str


class Trace(BaseModel):
    time: str
    agent: str
    action: str
    detail: str


class Review(Summary):
    sha256: str
    stage: str
    error: str
    approved: list[str]
    diff: str
    findings: list[Finding]
    events: list[Trace]


def public(run):
    result = {k: run[k] for k in ("id", "name", "mode", "created", "status", "approved",
                                  "events", "error", "diff", "stage")}
    result["findings"] = [{k: v for k, v in f.items() if k not in {"offset", "edits"}}
                          for f in run["findings"]]
    result["sha256"] = hashlib.sha256(run["html"].encode()).hexdigest()
    return result


def build(token: str, port: int) -> FastAPI:
    if not re.fullmatch("[A-Za-z0-9_-]{32,128}", token):
        raise ValueError("Use a random URL-safe owner secret of 32–128 characters.")

    @asynccontextmanager
    async def lifespan(app):
        jobs.migrate()
        stop = threading.Event()
        app.state.workers = [threading.Thread(target=jobs.scheduler, args=(stop, local_only),
                                              daemon=True) for local_only in (False, True)]
        for thread in app.state.workers:
            thread.start()
        try:
            yield
        finally:
            stop.set()
            for thread in app.state.workers:
                thread.join(2)

    app = FastAPI(title="Cuebraid", version="0.3.0", docs_url=None, redoc_url=None,
                  openapi_url=API+"/openapi.json", lifespan=lifespan)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = f"127.0.0.1:{port}"
        h = request.headers
        if (h.get("host") != host or h.get("origin", "http://" + host) != "http://" + host
                or h.get("sec-fetch-site", "none") not in ("none", "same-origin")):
            return Response(status_code=403)
        if request.url.path not in ASSETS and request.url.path != "/health":
            if not hmac.compare_digest(h.get("authorization", "").encode(), ("Bearer "+token).encode()):
                return JSONResponse({"detail": "Reconnect using the current owner token."}, 401)
        if request.method == "POST":
            size = h.get("content-length", "")
            if ("transfer-encoding" in h or not size.isascii() or not size.isdigit()
                    or len(size) > 7 or int(size) > 650000):
                return JSONResponse({"detail": "Submit a smaller JSON body."}, 413)
            if h.get("content-type", "").split(";")[0].lower() != "application/json":
                return JSONResponse({"detail": "Use application/json."}, 415)
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; "
                "object-src 'none'; base-uri 'none'; form-action 'none'"
        })
        return response

    @app.exception_handler(jobs.Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "Run not found."}, 404)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Check file name, HTML size, mode or selected changes."}, 422)

    @app.exception_handler(ValueError)
    async def rejected(request, exc):
        return JSONResponse({"detail": "Could not verify this change. Check source markup."}, 422)

    @app.get("/health")
    def health():
        if not all(t.is_alive() for t in app.state.workers):
            raise HTTPException(503, "Scheduler stopped.")
        with jobs.database() as db:
            db.execute("SELECT id FROM runs LIMIT 1")
        return {"version": app.version, "ready": True}

    @app.get(API+"/runs", response_model=Listing)
    def index():
        return dict(runs=jobs.history(), model=dict(name=agents.MODEL, ready=agents.ready()))

    @app.post(API+"/runs", status_code=202, response_model=Review)
    def submit(body: Intake, idempotency_key: str | None = Header(
            default=None, pattern=r"^[A-Za-z0-9_-]{16,96}$")):
        return public(jobs.create(body.name, body.html, body.mode, request_key=idempotency_key))

    @app.get(API+"/runs/{rid}", response_model=Review)
    def detail(rid: str):
        return public(jobs.read(rid))

    @app.post(API+"/runs/{rid}/approve", response_model=Review)
    def approve(rid: str, body: Approval):
        return public(jobs.action(rid, "approve", body.ids))

    @app.post(API+"/runs/{rid}/{action}", response_model=Review)
    def transition(rid: str, action: Literal["cancel", "retry"]):
        return public(jobs.action(rid, action))

    @app.delete(API+"/runs/{rid}")
    def delete(rid: str):
        jobs.action(rid, "delete")
        return {"deleted": True}

    @app.get(API+"/runs/{rid}/patch", response_class=PlainTextResponse)
    def download(rid: str):
        run = jobs.read(rid)
        if run["status"] != "approved":
            raise jobs.Conflict("Approval required.")
        return PlainTextResponse(run["diff"], headers={
            "Content-Disposition": 'attachment; filename="cuebraid.patch"'})

    @app.get("/{asset:path}", include_in_schema=False)
    def asset(asset: str):
        if "/" + asset not in ASSETS:
            raise HTTPException(404)
        name, mime = ASSETS["/"+asset]
        return Response((WEB/name).read_bytes(), media_type=mime)

    schema = app.openapi()
    schema["components"]["securitySchemes"] = {"owner": {"type": "http", "scheme": "bearer"}}
    schema["security"] = [{"owner": []}]
    schema["paths"]["/health"]["get"]["security"] = []
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8877)
    parser.add_argument("--container", action="store_true")
    args = parser.parse_args()
    secret = os.getenv("CUE_TOKEN")
    if not secret:
        import sys
        if args.container or not sys.stdout.isatty():
            sys.exit("Set CUE_TOKEN for unattended startup.")
        secret = secrets.token_urlsafe(32)
        print(f"Private session URL http://127.0.0.1:{args.port}/#token={secret}")
    uvicorn.run(build(secret, args.port), host="0.0.0.0" if args.container else "127.0.0.1",
                port=args.port, access_log=False, proxy_headers=False, limit_concurrency=24,
                timeout_keep_alive=4)
