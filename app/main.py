"""Maps Radar dashboard: login, firm feed, card view, status management."""

from __future__ import annotations

import csv
import hmac
import io
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import config, db, seed
from app.models import ALLOWED_STATUS, STATUS_LABELS

APP_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    conn = db.get_connection()
    try:
        db.init_schema(conn)
        added = seed.seed_if_empty(conn)
        if added:
            import logging

            logging.getLogger(__name__).info("Seeded %d demo firms", added)
    finally:
        conn.close()
    yield


app = FastAPI(
    title="Maps Radar",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.TRUSTED_HOSTS)
app.add_middleware(
    SessionMiddleware,
    secret_key=config.SESSION_SECRET,
    session_cookie=config.SESSION_COOKIE_NAME,
    max_age=config.SESSION_HOURS * 3600,
    same_site="lax",
    https_only=config.SESSION_HTTPS_ONLY,
)

app.mount(
    "/static",
    StaticFiles(directory=str(APP_DIR / "static")),
    name="static",
)


def _is_authed(request: Request) -> bool:
    return request.session.get("user") == config.DASHBOARD_LOGIN


def _csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


def _valid_csrf(request: Request, submitted: str) -> bool:
    expected = request.session.get("csrf", "")
    return expected != "" and hmac.compare_digest(expected, submitted or "")


def _deny() -> JSONResponse:
    return JSONResponse({"error": "login required"}, status_code=401)


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots() -> str:
    return "User-agent: *\nDisallow: /\n"


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    if not _is_authed(request):
        return RedirectResponse(url="/login", status_code=303)

    conn = db.get_connection()
    try:
        filters = db.get_filter_options(conn)
    finally:
        conn.close()

    cfg = config.get_config()

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "login": config.DASHBOARD_LOGIN,
            "site_host": config.SITE_HOST,
            "csrf": _csrf_token(request),
            "filters": filters,
            "status_labels": STATUS_LABELS,
            "config_city": cfg.get("city", ""),
            "config_queries": cfg.get("queries", []),
        },
    )


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str | None = None) -> HTMLResponse:
    if _is_authed(request):
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "error": error,
            "csrf": _csrf_token(request),
            "site_host": config.SITE_HOST,
        },
    )


@app.post("/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf: str = Form(""),
) -> RedirectResponse:
    if not _valid_csrf(request, csrf):
        return RedirectResponse(url="/login?error=1", status_code=303)

    login_ok = hmac.compare_digest(username.strip(), config.DASHBOARD_LOGIN)
    password_ok = hmac.compare_digest(password, config.DASHBOARD_PASSWORD)

    if not (login_ok and password_ok):
        return RedirectResponse(url="/login?error=1", status_code=303)

    request.session.clear()
    request.session["user"] = config.DASHBOARD_LOGIN
    request.session["csrf"] = secrets.token_urlsafe(32)

    return RedirectResponse(url="/", status_code=303)


@app.get("/logout")
async def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@app.get("/api/firms")
async def api_firms(
    request: Request,
    city: str = Query(""),
    query: str = Query(""),
    source: str = Query(""),
    has_website: str = Query(""),
    has_phone: str = Query(""),
    status: str = Query(""),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> JSONResponse:
    if not _is_authed(request):
        return _deny()

    hw: bool | None = None
    if has_website == "1":
        hw = True
    elif has_website == "0":
        hw = False

    hp: bool | None = None
    if has_phone == "1":
        hp = True
    elif has_phone == "0":
        hp = False

    conn = db.get_connection()
    try:
        firms = db.list_firms(
            conn,
            city=city or None,
            query=query or None,
            source=source or None,
            has_website=hw,
            has_phone=hp,
            status=status or None,
            limit=limit,
            offset=offset,
        )
        total = db.count_firms(
            conn,
            city=city or None,
            query=query or None,
            source=source or None,
            has_website=hw,
            has_phone=hp,
            status=status or None,
        )
    finally:
        conn.close()

    return JSONResponse({"firms": firms, "total": total})


@app.get("/api/firms/{firm_id}")
async def api_firm_detail(request: Request, firm_id: int) -> JSONResponse:
    if not _is_authed(request):
        return _deny()

    conn = db.get_connection()
    try:
        firm = db.get_firm(conn, firm_id)
    finally:
        conn.close()

    if not firm:
        return JSONResponse({"error": "not found"}, status_code=404)

    return JSONResponse({"firm": firm})


@app.post("/api/firms/{firm_id}/status")
async def api_update_status(
    request: Request,
    firm_id: int,
    status: str = Form(...),
    notes: str = Form(""),
    csrf: str = Form(""),
) -> JSONResponse:
    if not _is_authed(request):
        return _deny()

    if not _valid_csrf(request, csrf):
        return JSONResponse({"error": "invalid csrf"}, status_code=403)

    if status not in ALLOWED_STATUS:
        return JSONResponse({"error": "invalid status"}, status_code=400)

    conn = db.get_connection()
    try:
        firm = db.get_firm(conn, firm_id)
        if not firm:
            return JSONResponse({"error": "not found"}, status_code=404)

        db.update_firm_status(conn, firm_id, status, notes if notes else None)
    finally:
        conn.close()

    return JSONResponse({"ok": True, "status": status})


@app.get("/card/{firm_id}", response_class=HTMLResponse)
async def card_page(request: Request, firm_id: int) -> HTMLResponse:
    if not _is_authed(request):
        return RedirectResponse(url="/login", status_code=303)

    conn = db.get_connection()
    try:
        firm = db.get_firm(conn, firm_id)
    finally:
        conn.close()

    if not firm:
        return HTMLResponse("<h1>Not found</h1>", status_code=404)

    phones = []
    if firm.get("phones_json"):
        try:
            phones = json.loads(firm["phones_json"])
        except json.JSONDecodeError:
            pass

    emails = []
    if firm.get("emails_json"):
        try:
            emails = json.loads(firm["emails_json"])
        except json.JSONDecodeError:
            pass

    socials = {}
    if firm.get("socials_json"):
        try:
            socials = json.loads(firm["socials_json"])
        except json.JSONDecodeError:
            pass

    return templates.TemplateResponse(
        request,
        "card.html",
        {
            "firm": firm,
            "phones": phones,
            "emails": emails,
            "socials": socials,
            "csrf": _csrf_token(request),
            "status_labels": STATUS_LABELS,
            "site_host": config.SITE_HOST,
        },
    )


@app.get("/export/csv")
async def export_csv(
    request: Request,
    city: str = Query(""),
    query: str = Query(""),
    source: str = Query(""),
    has_website: str = Query(""),
    has_phone: str = Query(""),
    status: str = Query(""),
) -> StreamingResponse:
    if not _is_authed(request):
        return RedirectResponse(url="/login", status_code=303)

    hw: bool | None = None
    if has_website == "1":
        hw = True
    elif has_website == "0":
        hw = False

    hp: bool | None = None
    if has_phone == "1":
        hp = True
    elif has_phone == "0":
        hp = False

    conn = db.get_connection()
    try:
        firms = db.list_firms(
            conn,
            city=city or None,
            query=query or None,
            source=source or None,
            has_website=hw,
            has_phone=hp,
            status=status or None,
            limit=10000,
            offset=0,
        )
    finally:
        conn.close()

    output = io.StringIO()
    writer = csv.writer(output)

    header = [
        "id",
        "name",
        "city",
        "query",
        "rubric",
        "address",
        "phone",
        "website",
        "email",
        "rating",
        "reviews",
        "status",
        "source",
        "maps_url",
    ]
    writer.writerow(header)

    for firm in firms:
        writer.writerow(
            [
                firm.get("id", ""),
                firm.get("name", ""),
                firm.get("city", ""),
                firm.get("query", ""),
                firm.get("rubric", ""),
                firm.get("address", ""),
                firm.get("phone", ""),
                firm.get("website", ""),
                firm.get("email", ""),
                firm.get("rating", ""),
                firm.get("reviews", ""),
                firm.get("status", ""),
                firm.get("source", ""),
                firm.get("maps_url", ""),
            ]
        )

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=firms.csv"},
    )
