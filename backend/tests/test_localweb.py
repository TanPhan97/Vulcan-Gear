"""Only pages of this computer may use the local web server (localweb.py)."""

import mimetypes

import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from vulcan_gear import localweb
from vulcan_gear.app import app as real_app


@pytest.fixture
def client():
    app = FastAPI()

    @app.get("/")
    def page() -> str:
        return "page"

    @app.post("/api/thing")
    def thing() -> dict:
        return {"ok": True}

    localweb.protect(app)
    return TestClient(app, base_url="http://127.0.0.1:8765")


@pytest.mark.parametrize("host", ["127.0.0.1:50123", "localhost", "LOCALHOST:5173", "[::1]:8765"])
def test_this_computer_is_served(client, host):
    assert client.post("/api/thing", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host", ["evil.example", "127.0.0.1.evil.example", "192.168.1.5:80", "", "["]
)
def test_other_host_names_are_refused(client, host):
    r = client.get("/", headers={"Host": host})
    assert r.status_code == 403
    assert r.json() == {"detail": "Unknown host"}


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "cross-site"},
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1.evil.example:8765"},
        {"Origin": "null"},
    ],
)
def test_requests_from_other_sites_are_refused(client, headers):
    assert client.post("/api/thing", headers=headers).status_code == 403


@pytest.mark.parametrize(
    "headers",
    [
        {},  # programs: MCP server, scripts
        {"Sec-Fetch-Site": "none"},  # address typed by the user
        {"Sec-Fetch-Site": "same-origin", "Origin": "http://127.0.0.1:8765"},
        {"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:5173"},  # Vite dev server
    ],
)
def test_own_page_and_programs_are_served(client, headers):
    assert client.post("/api/thing", headers=headers).status_code == 200


def test_page_opens_from_a_link_but_not_in_a_foreign_frame(client):
    r = client.get("/", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 200
    assert r.headers["content-security-policy"] == "frame-ancestors 'self'"


def test_the_browser_asks_for_newer_files(client):
    assert client.get("/").headers["cache-control"] == "no-cache"


def test_a_cache_rule_of_the_app_stays():
    app = FastAPI()

    @app.get("/x")
    def x() -> Response:
        return Response("x", headers={"Cache-Control": "no-store"})

    localweb.protect(app)
    r = TestClient(app, base_url="http://127.0.0.1").get("/x")
    assert r.headers.get_list("cache-control") == ["no-store"]


def test_the_app_is_protected():
    c = TestClient(real_app, base_url="http://127.0.0.1")
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/health", headers={"Host": "evil.example"}).status_code == 403
    assert c.get("/api/health", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert (
        "access-control-allow-origin"
        not in c.get("/api/health", headers={"Origin": "http://localhost"}).headers
    )


def test_scripts_keep_their_type_whatever_the_registry_says():
    mimetypes.add_type("text/plain", ".js")
    localweb.fix_content_types()
    assert mimetypes.guess_type("assets/index.js")[0] == "text/javascript"
    assert mimetypes.guess_type("logo.svg")[0] == "image/svg+xml"
