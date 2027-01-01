"""Veltro backend: serves the website (apps/website) and the API under /api/.

Run locally:
  cd server && .venv/bin/uvicorn app.main:app --reload --port 8000

Add new API routes in this file (or in new modules under app/) with the /api/ prefix.
The security settings below follow Ticket Saathi: body size limit, no caching of API
responses, revalidation of pages, Content-Security-Policy.
"""
import logging
from functools import lru_cache
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("veltro")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WEBSITE_DIR = os.path.join(ROOT, "apps", "website")
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(ROOT, "server", "data"))
MAX_BODY_BYTES = 64 * 1024

ADMIN_DIR = os.path.join(ROOT, "apps", "admin")


@asynccontextmanager
async def lifespan(_app):
    from . import admin
    admin.init(os.environ.get("DATA_DIR", DATA_DIR))
    if not admin.USERS:
        log.warning("No admin users: set USER_<NAME>_PASSWORD (16+ characters) in the environment.")
    else:
        log.info("Admin users: %s", ", ".join(u[0] for u in admin.USERS.values()))
    yield


app = FastAPI(title="Veltro", docs_url=None, redoc_url=None, openapi_url=None, max_body_size=MAX_BODY_BYTES,
              lifespan=lifespan)

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    else:
        response.headers["Cache-Control"] = "no-cache"  # a deploy shows on the next reload
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ---------- Rate limit (per client address that uvicorn checked, plus a global cap) ----------
_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(name: str, request: Request, limit: int, per_seconds: int, global_limit: int = 1000) -> None:
    now = time.monotonic()
    client = request.client.host if request.client else "?"
    for key, cap in ((f"{name}:*", global_limit), (f"{name}:{client}", limit)):
        q = _hits[key]
        while q and now - q[0] > per_seconds:
            q.popleft()
        if len(q) >= cap:
            raise HTTPException(429, "Too many requests. Please wait a few minutes.")
        q.append(now)


# ---------- API ----------

@lru_cache(maxsize=1)
def check_pdf():
    """Exercise the installed renderer and fonts once per service process."""
    from .quotation import render
    from .admin import totals
    example = dict(project="Export check", width=1.5, depth=1.5, height=100, floors=30,
                   shafts=1, months=1, extra=0, tax=0,
                   rows=[dict(name="Test material", qty=60, kg=58, rate=500)])
    pdf, _ = render({"id": 1, "created": "2027-01-01 00:00:00"}, example, totals(example))
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise RuntimeError("Invalid PDF output")


@app.get("/api/health")
def health():
    try:
        check_pdf()
    except Exception as exc:
        log.exception("PDF readiness check failed")
        raise HTTPException(503, "PDF service unavailable") from exc
    return {"ok": True}


# Quote workspace API (/api/admin/...)
from . import admin as _admin  # noqa: E402
app.include_router(_admin.router)


# ---------- Admin page and website ----------
@app.get("/admin", include_in_schema=False)
def admin_redirect():
    return RedirectResponse("/admin/")


app.mount("/admin/", StaticFiles(directory=ADMIN_DIR, html=True), name="admin")

# Mounted last, so /api/ routes above take priority.
app.mount("/", StaticFiles(directory=WEBSITE_DIR, html=True), name="website")
