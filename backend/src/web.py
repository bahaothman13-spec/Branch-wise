"""Public frontend routes, independent of database adapter setup."""
from pathlib import Path

from flask import Blueprint, abort, redirect, request, send_from_directory, url_for

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
PAGES = frozenset(path.name for path in (FRONTEND / "pages").glob("*.html"))
ASSET_TYPES = {".css", ".js", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".woff", ".woff2", ".ico"}
HTML_CSP = (
    "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data:; font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
    "connect-src 'self'; object-src 'none'; form-action 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)
web_bp = Blueprint("web", __name__)


def _page_response(filename, *, nested=False):
    response = send_from_directory(FRONTEND / "pages" if nested else FRONTEND, filename)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = HTML_CSP
    return response


def _page_redirect(filename):
    target = (url_for("web.index") if filename in {"index.html", "login.html"}
              else url_for("web.page", page=filename.removesuffix(".html")))
    if request.query_string:
        target += "?" + request.query_string.decode("ascii", errors="replace")
    return redirect(target)


@web_bp.get("/")
def home():
    return _page_response("index.html")


@web_bp.get("/<page>.html")
def page_alias(page):
    filename = page + ".html"
    if filename not in PAGES | {"login.html", "index.html"}:
        abort(404)
    return _page_redirect(filename)


@web_bp.get("/index.html")
def index():
    return _page_response("index.html")


@web_bp.get("/pages/<page>.html")
def page(page):
    filename = page + ".html"
    if filename not in PAGES:
        abort(404)
    return _page_response(filename, nested=True)


@web_bp.get("/api/ui/<page>.html")
def legacy_page(page):
    filename = page + ".html"
    if filename not in PAGES | {"login.html", "index.html"}:
        abort(404)
    return _page_redirect("index.html" if page == "login" else filename)


@web_bp.get("/api/ui/assets/<path:filename>")
@web_bp.get("/assets/<path:filename>")
def asset(filename):
    if Path(filename).suffix.lower() not in ASSET_TYPES:
        abort(404)
    return send_from_directory(FRONTEND / "assets", filename)

