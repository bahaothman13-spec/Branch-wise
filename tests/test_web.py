"""Check real routes, resource links and cookie behavior without touching MySQL."""
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit

import pytest
from flask import Response

from src.application import create_app
from src.core.session_auth import IssuedSession, clear_session_cookies, set_session_cookies
from src.web import FRONTEND, PAGES


@pytest.fixture
def client():
    app = create_app({
        "APP_ENV": "test", "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test-key-only-" * 4,
        "SESSION_COOKIE_SECURE": False,
    }, with_mysql=False, serve_frontend=True)
    return app.test_client()


@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_index_is_home(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.data == (FRONTEND / "index.html").read_bytes()
    assert b'id="login-form"' in response.data
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]


@pytest.mark.parametrize("filename", sorted(PAGES))
def test_each_page_is_served(client, filename):
    response = client.get("/pages/" + filename)
    assert response.status_code == 200
    assert response.mimetype == "text/html"


@pytest.mark.parametrize("path,target", [
    ("/login.html", "/index.html"),
    ("/api/ui/login.html", "/index.html"),
    ("/api/ui/dashboard.html?id=42", "/pages/dashboard.html?id=42"),
    ("/dashboard.html?id=42", "/pages/dashboard.html?id=42"),
])
def test_old_links_keep_working(client, path, target):
    response = client.get(path)
    assert response.status_code == 302
    assert response.headers["Location"] == target


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        for attr in ("src", "href"):
            if values.get(attr):
                self.urls.append(values[attr])


@pytest.mark.parametrize("filename", ["index.html", "login.html"] + ["pages/" + name for name in sorted(PAGES)])
def test_local_page_resources_exist_and_serve(client, filename):
    parser = References()
    parser.feed((FRONTEND / filename).read_text(encoding="utf-8"))
    for url in parser.urls:
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        path = urljoin("/" + filename, url)
        response = client.get(path, follow_redirects=True)
        assert response.status_code == 200, (filename, url)


def test_css_local_image_paths_still_work(client):
    for css in (FRONTEND / "assets/css").rglob("*.css"):
        for raw_url in re.findall(r"url\(([^)]+)\)", css.read_text(encoding="utf-8")):
            url = raw_url.strip("\"' ")
            if urlsplit(url).scheme:
                continue
            path = urljoin("/" + css.relative_to(FRONTEND).as_posix(), url)
            assert client.get(path).status_code == 200, (css, url)


@pytest.mark.parametrize("path", [
    "/.env", "/backend/.env", "/database/BranchWise_Database.sql",
    "/assets/../../backend/.env", "/assets/config.py", "/missing.html",
    "/api/ui/missing.html",
])
def test_private_and_missing_files_are_not_served(client, path):
    assert client.get(path).status_code == 404


def test_api_retains_json_and_restrictive_policy(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json["status"] == "ok"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert client.get("/api/not-found").is_json


@pytest.mark.parametrize("production", [False, True])
def test_root_page_can_read_csrf_but_session_stays_api_scoped(production):
    response = set_session_cookies(Response(), IssuedSession(
        session_token="s" * 43, csrf_token="c" * 43,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        max_age_seconds=3600,
    ), production=production)
    cookies = response.headers.getlist("Set-Cookie")
    session = next(c for c in cookies if c.startswith("branchwise_session="))
    csrf = next(c for c in cookies if c.startswith("branchwise_csrf=" + "c" * 43))
    assert "Path=/api" in session and "HttpOnly" in session
    assert "Path=/;" in csrf and "HttpOnly" not in csrf
    assert ("Secure" in session) == production
    assert ("Secure" in csrf) == production
    assert any("branchwise_csrf=;" in c and "Path=/api" in c for c in cookies)
    cleared = clear_session_cookies(Response(), production=production)
    assert len(cleared.headers.getlist("Set-Cookie")) == 3


def test_factory_builds_independent_apps():
    config = {"APP_ENV": "test", "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"}
    first = create_app(config, with_mysql=False)
    second = create_app(config, with_mysql=False)
    assert first is not second
    assert set(first.view_functions) == set(second.view_functions)


def test_full_mysql_app_registers_features_without_opening_database():
    app = create_app({
        "APP_ENV": "development", "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "mysql+mysqlconnector://test:unused@127.0.0.1/branchwise",
        "SECRET_KEY": "test-only-configuration-" * 3,
        "SESSION_COOKIE_SECURE": False,
    }, serve_frontend=True)
    assert len(list(app.url_map.iter_rules())) > 70
    client = app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/api/users/me").status_code == 401
    assert client.get("/api/products").status_code == 401
    assert client.get("/api/health").json == {"status": "ok"}


def test_production_requires_verified_database_tls():
    with pytest.raises(ValueError, match="verified MySQL TLS"):
        create_app({
            "APP_ENV": "production", "DEBUG": False,
            "SQLALCHEMY_DATABASE_URI": "mysql+mysqlconnector://test:unused@127.0.0.1/branchwise",
            "SECRET_KEY": "test-only-configuration-" * 3,
            "SESSION_COOKIE_SECURE": True,
        })


def test_api_is_independent_from_frontend():
    app = create_app({"APP_ENV": "test", "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"},
                     with_mysql=False)
    client = app.test_client()
    assert client.get("/api/health").json == {"status": "ok"}
    assert client.get("/").status_code == 404
    assert client.get("/index.html").status_code == 404
    assert client.get("/assets/js/core/api-client.js").status_code == 404


def test_production_accepts_remote_aiven_schema_with_verified_tls(tmp_path):
    ca = tmp_path / "ca.pem"
    ca.write_text("test placeholder; never used to connect")
    app = create_app({
        "APP_ENV": "production", "DEBUG": False, "SESSION_COOKIE_SECURE": True,
        "SECRET_KEY": "test-only-configuration-" * 3,
        "SQLALCHEMY_DATABASE_URI": "mysql+mysqlconnector://test:unused@mysql.example.aivencloud.com:12345/defaultdb",
        "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {
            "ssl_ca": str(ca), "ssl_verify_cert": True, "ssl_verify_identity": True,
        }},
    })
    assert app.test_client().get("/api/health").status_code == 200
