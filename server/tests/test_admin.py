"""Quote workspace tests (replaces apps/admin/test.py). Run: cd server && .venv/bin/pytest -q"""
import secrets

import pytest
from fastapi.testclient import TestClient

PW = {"Zakir": secrets.token_hex(12), "Ayaz": secrets.token_hex(12)}
H = {"X-Veltro": "1"}
QUOTE = dict(project="Thane", width=1.5, depth=1.5, height=100, shafts=1, floors=30, months=3, extra=0, tax=0,
             notes="", rows=[dict(name="Ledger", qty=400, kg=4.4, rate=None)])


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    for name, pw in PW.items():
        monkeypatch.setenv(f"USER_{name.upper()}_PASSWORD", pw)
    monkeypatch.setenv("USER_SHORT_PASSWORD", "too-short")          # ignored: under 16 characters
    from app import admin, main
    admin.USERS = admin.load_users()
    main._hits.clear()
    with TestClient(main.app) as c:
        yield c


def login(c, name):
    r = c.post("/api/admin/login", json={"name": name, "password": PW[name.title()]}, headers=H)
    assert r.status_code == 200, r.text
    return r


def test_pages(client):
    assert "Veltro" in client.get("/").text
    page = client.get("/admin/").text
    assert "Quote workspace" in page and '<script src="admin.js?v=quotation2">' in page and "<script>" not in page
    assert 'id="simulate"' not in page and client.get("/admin/roi.js").status_code == 200
    assert 'id="account"' in page
    assert all(f'data-mode="{mode}"' in page for mode in ("system", "light", "dark"))
    assert client.get("/admin/admin.js").status_code == 200
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/admin/"
    # The old Node server and test are not served any more.
    assert client.get("/admin/server.mjs").status_code == 404


def test_users_from_environment(client):
    from app import admin
    assert sorted(u[0] for u in admin.USERS.values()) == ["Ayaz", "Zakir"]


def test_two_users_share_quotes(client):
    # Port of the Node test: Zakir saves, Ayaz sees it and saves a revision.
    assert client.get("/api/admin/quotes", headers=H).status_code == 401
    assert client.post("/api/admin/login", json={"name": "Zakir", "password": "wrong"}, headers=H).status_code == 401
    login(client, "Zakir")
    assert client.get("/api/admin/me", headers=H).json() == "Zakir"
    assert client.post("/api/admin/quotes", json=dict(QUOTE, shafts=-1), headers=H).status_code == 422
    assert client.post("/api/admin/quotes", json=QUOTE, headers=H).status_code == 201
    client.post("/api/admin/logout", headers=H)
    assert client.get("/api/admin/quotes", headers=H).status_code == 401

    login(client, "ayaz")                                            # name is case-insensitive
    record = client.get("/api/admin/quotes", headers=H).json()[0]
    assert record["author"] == "Zakir" and record["data"] == QUOTE
    client.post("/api/admin/quotes", json=dict(QUOTE, months=5), headers=H)
    quotes = client.get("/api/admin/quotes", headers=H).json()
    assert len(quotes) == 2 and quotes[0]["author"] == "Ayaz" and quotes[0]["data"]["months"] == 5


def test_header_required(client):
    login(client, "Zakir")
    assert client.get("/api/admin/quotes").status_code == 403
    assert client.post("/api/admin/login", json={"name": "Zakir", "password": PW["Zakir"]}).status_code == 403


def test_cookie_flags(client):
    cookie = login(client, "Zakir").headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "max-age=28800" in cookie


def test_login_rate_limited(client):
    for _ in range(6):
        client.post("/api/admin/login", json={"name": "Zakir", "password": "wrong"}, headers=H)
    assert client.post("/api/admin/login", json={"name": "Zakir", "password": PW["Zakir"]}, headers=H).status_code == 429


def test_sessions_survive_restart(client, tmp_path):
    login(client, "Zakir")
    from app import main
    with TestClient(main.app) as again:                              # new app start, same database
        again.cookies.update(client.cookies)
        assert again.get("/api/admin/me", headers=H).json() == "Zakir"


def test_server_totals_decimal_and_partial(client):
    login(client, "Zakir")
    q = dict(QUOTE, shafts=2, months=3, extra=1000, tax=18,
             rows=[dict(name="Vertical", qty=10, kg=14.2, rate=45), dict(name="Net", qty=5, kg=1, rate=None),
                   dict(name="Pipe", qty=3, kg=0.1, rate=0.1)])
    client.post("/api/admin/quotes", json=q, headers=H)
    t = client.get("/api/admin/quotes", headers=H).json()[0]["totals"]
    # pcs = (10+5+3)*2 = 36; kg = 20*14.2 + 10*1 + 6*0.1 = 294.6; rent/mo = 20*45 + 6*0.1 = 900.6
    # total = (900.6*3 + 1000) * 1.18 = 4368.124 -> 4368.12
    assert t == {"pcs": 36.0, "weight": 294.6, "monthly": 900.6, "total": 4368.12, "missing": 1, "partial": True}


def test_catalogue_seeded_and_editable(client):
    login(client, "Zakir")
    items = client.get("/api/admin/catalogue", headers=H).json()
    names = {i["name"]: i for i in items}
    assert names["Cuplock Vertical 3 m"]["rate"] == 45 and names["Swivel Coupler"]["kg"] == 1.0
    assert names["Safety Net"]["rate"] is None and "confirm" in names["MS Pipe 40 mm x 2.2 m"]["note"]
    item = names["Steel Plank 2 m"]
    assert client.post("/api/admin/catalogue", json=dict(id=item["id"], name=item["name"], unit="Pc", kg=18.5, rate=95, note=""), headers=H).json() == item["id"]
    new_id = client.post("/api/admin/catalogue", json=dict(name="Toe Board", unit="Pc", kg=None, rate=None, note="new"), headers=H).json()
    after = {i["name"]: i for i in client.get("/api/admin/catalogue", headers=H).json()}
    assert after["Steel Plank 2 m"]["rate"] == 95 and after["Steel Plank 2 m"]["updated_by"] == "Zakir"
    assert after["Toe Board"]["id"] == new_id
    assert client.post("/api/admin/catalogue", json=dict(name="Toe Board"), headers=H).status_code == 409


def test_saved_quote_keeps_its_rate_after_catalogue_change(client):
    login(client, "Zakir")
    client.post("/api/admin/quotes", json=dict(QUOTE, rows=[dict(name="Steel Plank 2 m", qty=4, kg=18.5, rate=90)]), headers=H)
    plank = next(i for i in client.get("/api/admin/catalogue", headers=H).json() if i["name"] == "Steel Plank 2 m")
    client.post("/api/admin/catalogue", json=dict(id=plank["id"], name=plank["name"], kg=18.5, rate=120), headers=H)
    assert client.get("/api/admin/quotes", headers=H).json()[0]["data"]["rows"][0]["rate"] == 90


def test_delete_and_restore_single_revision(client):
    path = "/api/admin/quotes"
    assert client.post(path + "/1/delete", headers=H).status_code == 401
    login(client, "Zakir")
    for _ in range(2):
        assert client.post(path, headers=H, json=QUOTE).status_code == 201
    original = client.get(path, headers=H).json()
    target = path + "/" + str(original[0]["id"])
    assert client.post(target + "/delete").status_code == 403
    assert client.post(target + "/delete", headers=H).status_code == 200
    assert client.post(target + "/delete", headers=H).status_code == 404
    client.post("/api/admin/logout", headers=H)
    assert client.get(path + "?deleted=true", headers=H).status_code == 401
    assert client.post(target + "/restore", headers=H).status_code == 401
    login(client, "Ayaz")
    assert client.get(path, headers=H).json() == original[1:]
    assert client.get(path + "?deleted=true", headers=H).json() == original[:1]
    assert client.post(target + "/restore", headers=H).status_code == 200
    assert client.get(path, headers=H).json() == original
    assert client.get(path + "?deleted=true", headers=H).json() == []


def test_quote_pdf(client, tmp_path):
    path = "/api/admin/quotes"
    assert client.get(path + "/1/pdf", headers=H).status_code == 401
    login(client, "Zakir")
    q = dict(QUOTE, customer="Customer", site="Thane", terms="Payment on dispatch", confirmed=True)
    for draft in (True, False):
        if not draft:
            q["rows"] = [dict(name="Ledger", qty=2, kg=4.4, rate=20)]
        key = client.post(path, json=q, headers=H).json()
        url = f"{path}/{key}"
        response = client.get(url + "/pdf", headers=H)
        assert response.content.startswith(b"%PDF-")
        assert ("DRAFT" in response.headers["content-disposition"]) == draft
        assert response.headers["cache-control"] == "no-store"
        assert client.get(url + "/pdf").status_code == 403
        client.post(url + "/delete", headers=H)
        assert client.get(url + "/pdf", headers=H).status_code == 404


def test_export_failure_is_json(client, monkeypatch):
    from app import main, quotation
    login(client, "Zakir")
    path = "/api/admin/quotes"
    q = dict(QUOTE, months=1, rows=[dict(name="Material", qty=60, kg=58, rate=500)])
    key = client.post(path, headers=H, json=q).json()
    url = f"{path}/{key}/pdf"
    assert client.get(url, headers=H).content.startswith(b"%PDF-")
    main.check_pdf.cache_clear()
    with monkeypatch.context() as patch:
        def unavailable(*args):
            raise PermissionError("private path")
        patch.setattr(quotation, "render", unavailable)
        r = client.get(url, headers=H)
        assert r.status_code == 503 and "Your quote is saved" in r.json()["detail"]
        assert "private path" not in r.text
        assert client.get("/api/health").status_code == 503
    assert client.get("/api/health").status_code == 200
    assert client.get(url, headers=H).status_code == 200
