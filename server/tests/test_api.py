"""API tests. Run: cd server && .venv/bin/pytest -q"""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from app import main
    main._hits.clear()
    with TestClient(main.app) as c:
        yield c


def test_website_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Veltro" in r.text
    assert r.headers["cache-control"] == "no-cache"
    assert client.get("/site.js").status_code == 200


def test_health(client):
    r = client.get("/api/health")
    assert r.json() == {"ok": True} and r.headers["cache-control"] == "no-store"


def test_no_api_docs(client):
    assert "paths" not in client.get("/openapi.json").text


def test_body_size_limit(client):
    r = client.post("/api/health", content=b"x" * (200 * 1024), headers={"content-type": "application/json"})
    assert r.status_code in (405, 413)


def test_csp_allows_the_page(client):
    # The page must not need inline scripts or external files, or the CSP blocks them.
    html = client.get("/").text
    assert "<script>" not in html
    assert "http://" not in html and "https://" not in html.replace("https://www.w3.org", "")
