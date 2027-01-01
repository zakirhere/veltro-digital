"""Veltro quote workspace: admin API under /api/admin/ (moved from apps/admin/server.mjs).

Users come from environment variables USER_<NAME>_PASSWORD (16+ characters each), for example
USER_ZAKIR_PASSWORD and USER_AYAZ_PASSWORD. Add USER_ADMIN_PASSWORD for a shared account or
USER_MOHSIN_PASSWORD for a new person; every quote records who saved it.

Kept from the Node version: scrypt password hashing with constant-time comparison, 8-hour sessions
in an HttpOnly SameSite=Strict cookie, login rate limit, the X-Veltro: 1 header on every request,
server-side validation, quotes stored as JSON with author, id and UTC time, immutable with reversible deletion.
Added: sessions stored in SQLite (survive restarts), editable material catalogue, server-side totals
with decimal arithmetic.
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

router = APIRouter(prefix="/api/admin")

SESSION_HOURS = 8
COOKIE = "veltro_admin"
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"

# ---------- Users ----------

def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def load_users() -> dict:
    """{lowercase name: (display name, salt, digest)} from USER_<NAME>_PASSWORD variables."""
    users, seen = {}, set()
    for key, value in os.environ.items():
        if not (key.startswith("USER_") and key.endswith("_PASSWORD")):
            continue
        name = key[5:-9].replace("_", " ").title()
        if not name or len(value) < 16 or value in seen:
            continue  # too short or reused passwords are ignored
        seen.add(value)
        salt = secrets.token_bytes(16)
        users[name.lower()] = (name, salt, _scrypt(value, salt))
    return users


USERS = load_users()

# ---------- Storage ----------

_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  author TEXT NOT NULL,
  created TEXT NOT NULL,
  data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deleted_quotes (
  quote_id INTEGER PRIMARY KEY REFERENCES quotes(id),
  deleted_by TEXT NOT NULL,
  deleted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user TEXT NOT NULL,
  expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalogue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  unit TEXT NOT NULL DEFAULT 'Pc',
  kg REAL,
  rate REAL,
  note TEXT NOT NULL DEFAULT '',
  updated TEXT NOT NULL,
  updated_by TEXT NOT NULL
);
"""

# Lotus Trading Co. quotation 26-27/16, 5 May 2026 (reference, subject to vendor reconfirmation).
SEED_CATALOGUE = [
    ("Cuplock Vertical 3 m", 14.2, 45, ""),
    ("Ledger 1150 mm", 4.2, 18, ""),
    ("Ledger 1450 mm", 6.0, 22.5, ""),
    ("Ledger 1750 mm", 6.3, 27, ""),
    ("Ledger 2150 mm", 7.2, 33, ""),
    ("MS Pipe 40 mm x 1.6 m", 5.28, 40, ""),
    ("MS Pipe 40 mm x 1.8 m", 5.94, 45, ""),
    ("MS Pipe 40 mm x 1.9 m", 6.27, 47.5, ""),
    ("MS Pipe 40 mm x 2.1 m", 6.93, 52.5, ""),
    ("MS Pipe 40 mm x 2.2 m", 6.93, 55, "Quoted weight looks wrong; confirm"),
    ("MS Pipe 40 mm x 2.4 m", 7.92, 60, ""),
    ("MS Pipe 40 mm x 2.8 m", 9.24, 70, ""),
    ("Base Jack 600 mm", 3.5, 20, ""),
    ("Swivel Coupler", 1.0, 9, ""),
    ("Steel Plank 2 m", 18.5, 90, ""),
    ("Joint Pin", 0.4, None, "Rate to confirm"),
    ("Ledger 1200 mm", 4.4, None, "Approximate weight; rate to confirm"),
    ("Safety Net", None, None, "Weight and rate to confirm"),
    ("Full-height Barricade", None, None, "Weight and rate to confirm"),
    ("H Frame", None, None, "Weight and rate to confirm"),
    ("Adjustable Props", None, None, "Weight and rate to confirm"),
    ("U Jack", None, None, "Weight and rate to confirm"),
]


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def init(data_dir: str) -> None:
    global _conn
    os.makedirs(data_dir, exist_ok=True)
    _conn = sqlite3.connect(os.path.join(data_dir, "veltro.db"), check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode = WAL")
    with _lock:
        _conn.executescript(SCHEMA)
        if _conn.execute("SELECT COUNT(*) FROM catalogue").fetchone()[0] == 0:
            ts = now_utc()
            _conn.executemany(
                "INSERT INTO catalogue (name, unit, kg, rate, note, updated, updated_by) VALUES (?, 'Pc', ?, ?, ?, ?, 'Lotus 26-27/16')",
                [(n, kg, rate, note, ts) for n, kg, rate, note in SEED_CATALOGUE])
        _conn.commit()


def _q(sql: str, params=()) -> list:
    with _lock:
        return _conn.execute(sql, params).fetchall()


def _x(sql: str, params=()) -> int:
    with _lock:
        cur = _conn.execute(sql, params)
        _conn.commit()
        return cur.lastrowid


# ---------- Auth ----------

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_header(request: Request) -> None:
    """Every admin request must send X-Veltro: 1 (blocks cross-site form posts)."""
    if request.headers.get("x-veltro") != "1":
        raise HTTPException(403, "Forbidden")


def current_user(request: Request) -> str:
    require_header(request)
    token = request.cookies.get(COOKIE)
    if token:
        rows = _q("SELECT user, expires FROM sessions WHERE token_hash = ?", (_hash(token),))
        if rows and rows[0]["expires"] > now_utc():
            return rows[0]["user"]
    raise HTTPException(401, "Sign in required")


class LoginIn(BaseModel):
    name: str = Field(max_length=60)
    password: str = Field(max_length=200)


@router.post("/login", dependencies=[Depends(require_header)])
def login(body: LoginIn, request: Request, response: Response):
    from .main import rate_limit  # shared limiter
    rate_limit("admin-login", request, 6, 300, global_limit=30)
    user = USERS.get(body.name.strip().lower())
    ok = user is not None and hmac.compare_digest(_scrypt(body.password, user[1]), user[2])
    if not ok:
        raise HTTPException(401, "Check your login")
    token = secrets.token_hex(32)
    expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    _x("DELETE FROM sessions WHERE expires < ?", (now_utc(),))
    old = request.cookies.get(COOKIE)
    if old:
        _x("DELETE FROM sessions WHERE token_hash = ?", (_hash(old),))
    _x("INSERT INTO sessions (token_hash, user, expires) VALUES (?, ?, ?)", (_hash(token), user[0], expires))
    response.set_cookie(COOKIE, token, max_age=SESSION_HOURS * 3600, httponly=True, samesite="strict",
                        secure=COOKIE_SECURE, path="/")
    return user[0]


@router.post("/logout")
def logout(request: Request, response: Response, user: str = Depends(current_user)):
    _x("DELETE FROM sessions WHERE token_hash = ?", (_hash(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE, path="/")
    return True


@router.get("/me")
def me(user: str = Depends(current_user)):
    return user


# ---------- Quotes ----------

class Row(BaseModel, extra="forbid"):
    name: str = Field(min_length=1, max_length=2000)
    qty: int = Field(ge=0, le=100000)
    kg: float = Field(ge=0, le=10000)
    rate: Optional[float] = Field(default=None, ge=0, le=1_000_000)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("blank")
        return v


class Quote(BaseModel, extra="forbid"):
    customer: str = Field(default="", max_length=120)
    site: str = Field(default="", max_length=160)
    validDays: int = Field(default=15, ge=1, le=365)
    terms: str = Field(default="", max_length=1600)
    confirmed: bool = False
    project: str = Field(min_length=1, max_length=2000)
    notes: str = Field(max_length=2000)
    width: float = Field(ge=0.01, le=10000)
    depth: float = Field(ge=0.01, le=10000)
    height: float = Field(ge=0.01, le=10000)
    shafts: int = Field(ge=1, le=1000)
    floors: int = Field(ge=1, le=1000)
    months: int = Field(ge=1, le=1000)
    extra: float = Field(ge=0, le=1e9)
    tax: float = Field(ge=0, le=100)
    rows: list[Row] = Field(min_length=1, max_length=100)

    @field_validator("project")
    @classmethod
    def _project(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("blank")
        return v


def totals(q: dict) -> dict:
    """Server-side totals with decimal arithmetic (same rules as the page).

    quantity = qty per shaft x shafts; weight = quantity x kg; monthly rent = quantity x rate;
    total = (monthly rent x months + one-time fees) x (1 + tax/100). Rows without a rate add to
    quantity and weight but not to money; then the total is partial.
    """
    D = lambda x: Decimal(str(x))
    shafts = D(q["shafts"])
    pcs = weight = monthly = Decimal(0)
    missing = 0
    for r in q["rows"]:
        n = D(r["qty"]) * shafts
        pcs += n
        weight += n * D(r["kg"])
        if r.get("rate") is None:
            missing += 1 if n else 0
        else:
            monthly += n * D(r["rate"])
    total = (monthly * D(q["months"]) + D(q["extra"])) * (1 + D(q["tax"]) / 100)
    cents = lambda d: float(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return {"pcs": cents(pcs), "weight": cents(weight), "monthly": cents(monthly), "total": cents(total),
            "missing": missing, "partial": missing > 0}


@router.get("/quotes")
def list_quotes(deleted: bool = False, user: str = Depends(current_user)):
    out = []
    for r in _q("SELECT id, author, created, data FROM quotes WHERE (id IN (SELECT quote_id FROM deleted_quotes)) = ? ORDER BY id DESC", (int(deleted),)):
        data = json.loads(r["data"])
        out.append({"id": r["id"], "author": r["author"], "created": r["created"], "data": data, "totals": totals(data)})
    return out


@router.get("/quotes/{quote_id}/pdf")
def quote_pdf(quote_id: int, user: str = Depends(current_user)):
    rows = _q("SELECT id, created, data FROM quotes WHERE id=? AND id NOT IN "
              "(SELECT quote_id FROM deleted_quotes)", (quote_id,))
    if not rows:
        raise HTTPException(404, "Save or restore this quote first.")
    data = json.loads(rows[0]["data"])
    try:
        from .quotation import render
        content, filename = render(rows[0], data, totals(data))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        import logging
        logging.getLogger("veltro").exception("PDF export failed for quote %s", quote_id)
        raise HTTPException(503, "PDF export is temporarily unavailable. Your quote is saved. Try again.") from exc
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{filename}"'})


@router.post("/quotes/{quote_id}/delete")
def trash_quote(quote_id: int, user: str = Depends(current_user)):
    with _lock, _conn:
        cur = _conn.execute(
            "INSERT OR IGNORE INTO deleted_quotes (quote_id, deleted_by, deleted_at) "
            "SELECT id, ?, ? FROM quotes WHERE id = ?", (user, now_utc(), quote_id))
        if not cur.rowcount:
            raise HTTPException(404, "Quote unavailable or already deleted. Refresh saved quotes.")
    return True


@router.post("/quotes/{quote_id}/restore")
def restore_quote(quote_id: int, user: str = Depends(current_user)):
    with _lock, _conn:
        if not _conn.execute("DELETE FROM deleted_quotes WHERE quote_id = ?", (quote_id,)).rowcount:
            raise HTTPException(404, "Quote unavailable or already restored. Refresh saved quotes.")
    return True


@router.post("/quotes", status_code=201)
def save_quote(body: Quote, user: str = Depends(current_user)):
    data = body.model_dump(exclude_unset=True)
    return _x("INSERT INTO quotes (author, created, data) VALUES (?, ?, ?)", (user, now_utc(), json.dumps(data)))


# ---------- Material catalogue ----------
# Rows copy name, weight and rate into a quote when added, so saved quotes keep their rates
# when the catalogue changes later.

class Item(BaseModel, extra="forbid"):
    id: Optional[int] = None
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="Pc", min_length=1, max_length=20)
    kg: Optional[float] = Field(default=None, ge=0, le=10000)
    rate: Optional[float] = Field(default=None, ge=0, le=1_000_000)
    note: str = Field(default="", max_length=300)


@router.get("/catalogue")
def list_catalogue(user: str = Depends(current_user)):
    return [dict(r) for r in _q("SELECT id, name, unit, kg, rate, note, updated, updated_by FROM catalogue ORDER BY name")]


@router.post("/catalogue")
def save_item(body: Item, user: str = Depends(current_user)):
    name = body.name.strip()
    try:
        if body.id is None:
            return _x("INSERT INTO catalogue (name, unit, kg, rate, note, updated, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (name, body.unit.strip(), body.kg, body.rate, body.note.strip(), now_utc(), user))
        if not _q("SELECT 1 FROM catalogue WHERE id = ?", (body.id,)):
            raise HTTPException(404, "Missing item")
        _x("UPDATE catalogue SET name=?, unit=?, kg=?, rate=?, note=?, updated=?, updated_by=? WHERE id=?",
           (name, body.unit.strip(), body.kg, body.rate, body.note.strip(), now_utc(), user, body.id))
        return body.id
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An item with this name already exists")
