"""Real SQL checks, opt-in against an isolated local branchwise_audit* schema.

Never uses backend/.env. Set BRANCHWISE_TEST_DATABASE_URL explicitly.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from uuid import uuid4
import threading
from http.server import ThreadingHTTPServer
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path

import pytest
from sqlalchemy import event, text
from sqlalchemy.engine import make_url
import requests
from werkzeug.serving import make_server

from src.application import create_app
from src.config.database import db
from src.repositories.mysql.mysql_rate_limit_store import MySQLRateLimitStore


@pytest.fixture(scope="module")
def sql_app():
    uri = os.environ.get("BRANCHWISE_TEST_DATABASE_URL")
    if not uri:
        pytest.skip("Set BRANCHWISE_TEST_DATABASE_URL for isolated MySQL integration tests.")
    url = make_url(uri)
    if url.host not in {"localhost", "127.0.0.1"} or not (url.database or "").startswith("branchwise_audit"):
        pytest.fail("Integration writes require localhost + branchwise_audit* database.")
    app = create_app({
        "TESTING": True, "APP_ENV": "test", "DEBUG": False,
        "SQLALCHEMY_DATABASE_URI": uri,
        "SQLALCHEMY_ENGINE_OPTIONS": {"pool_pre_ping": True, "pool_size": 10},
        "SECRET_KEY": "isolated-test-configuration-only-" * 2,
        "SESSION_COOKIE_SECURE": False,
        "LOGIN_RATE_LIMIT_IDENTIFIER_LIMIT": 100,
        "LOGIN_RATE_LIMIT_CLIENT_LIMIT": 10000,
    })
    with app.app_context():
        engine = db.engine
    app.sql_errors = []

    def collect_error(context):
        app.sql_errors.append(str(context.original_exception))

    event.listen(engine, "handle_error", collect_error)
    yield app
    event.remove(engine, "handle_error", collect_error)
    engine.dispose()


class API:
    def __init__(self, app):
        self.app = app
        self.client = app.test_client()

    def request(self, method, path, body=None, *, expected=200, key=None):
        headers = {}
        cookie = self.client.get_cookie("branchwise_csrf", path="/")
        if cookie:
            headers["X-CSRF-Token"] = cookie.value
        if key:
            headers["Idempotency-Key"] = key
        self.app.sql_errors.clear()
        response = self.client.open("/api" + path, method=method, json=body, headers=headers)
        assert response.status_code == expected, (method, path, response.json, self.app.sql_errors)
        return response.json


@pytest.fixture(scope="module")
def owner(sql_app):
    api = API(sql_app)
    email = "audit-" + uuid4().hex + "@example.test"
    password = "Audit-test-password-42!"
    api.request("POST", "/auth/register", {
        "owner_name": "Audit Owner", "business_name": "Audit Business",
        "email": email, "password": password,
    }, expected=201)
    api.request("POST", "/auth/login", {"email": email, "password": password})
    api.identity = api.request("GET", "/users/me")["data"]
    api.branch = api.request("POST", "/branches", {"name": "Audit source"}, expected=201)["data"]["branch_id"]
    api.destination = api.request("POST", "/branches", {"name": "Audit destination"}, expected=201)["data"]["branch_id"]
    category = api.request("POST", "/categories", {"name": "Audit category"}, expected=201)["data"]["category_id"]
    api.product = api.request("POST", "/products", {
        "name": "Audit product", "product_code": "AUD-" + uuid4().hex[:12],
        "category_id": category, "selling_price": "5.125", "cost_price": "2.500",
    }, expected=201)["data"]["product_id"]
    api.variant = api.request("GET", f"/products/{api.product}/variants")["data"][0]["variant_id"]
    api.supplier = api.request("POST", "/suppliers", {"name": "Audit supplier"}, expected=201)["data"]["id"]
    return api


def test_purchase_receipt_and_idempotency(owner):
    order = owner.request("POST", "/purchase-orders", {
        "supplier_id": owner.supplier, "branch_id": owner.branch,
        "items": [{"variant_id": owner.variant, "quantity": 20, "purchase_cost": "2.500"}],
    }, expected=201)["data"]
    assert order["expected_total_cost"] == "50.000"
    payload = {"request_key": uuid4().hex, "items": [{
        "purchase_order_line_id": order["items"][0]["id"], "received_quantity": 20,
    }]}
    owner.request("POST", f"/purchase-orders/{order['id']}/receipts", payload, expected=201)
    # Same request key must not add another 20 units.
    replay = owner.request("POST", f"/purchase-orders/{order['id']}/receipts", payload)
    assert replay["replayed"] is True
    complete = owner.request("GET", f"/purchase-orders/{order['id']}")["data"]
    assert complete["status"] == "RECEIVED"
    assert complete["items"][0]["received_qty"] == 20


def test_sale_and_return(owner):
    # Seed independently so this test also works when run alone.
    owner.request("POST", f"/branches/{owner.branch}/inventory/adjustments", {
        "product_variant_id": owner.variant, "direction": "INCREASE", "quantity": 10,
        "reason": "Isolated audit fixture",
    }, expected=201, key=uuid4().hex)
    payload = {"branch_id": owner.branch, "items": [{
        "product_id": owner.product, "product_variant_id": owner.variant, "quantity": 2,
    }]}
    operation_key = uuid4().hex
    sale = owner.request("POST", "/sales", payload, expected=201, key=operation_key)["data"]
    owner.sale = sale["sale_id"]
    replay = owner.request("POST", "/sales", payload, key=operation_key)
    assert replay["replayed"] is True
    detail = owner.request("GET", f"/sales/{owner.sale}")
    assert detail["data"]
    returned = owner.request("POST", "/returns", {
        "original_sale_id": owner.sale, "reason": "Audit linked return",
        "items": [{"product_variant_id": owner.variant, "quantity": 1}],
    }, expected=201, key=uuid4().hex)["data"]
    owner.request("POST", f"/returns/{returned['return_id']}/inspections", {
        "items": [{"return_item_id": returned["items"][0]["return_item_id"],
                   "quantity": 1, "condition": "RESALABLE"}],
    }, expected=201, key=uuid4().hex)


def test_transfer_dispatch_and_receipt(owner):
    owner.request("POST", f"/branches/{owner.branch}/inventory/adjustments", {
        "product_variant_id": owner.variant, "direction": "INCREASE", "quantity": 10,
        "reason": "Isolated transfer fixture",
    }, expected=201, key=uuid4().hex)
    transfer = owner.request("POST", "/stock-transfers", {
        "source_branch_id": owner.branch, "destination_branch_id": owner.destination,
        "items": [{"product_variant_id": owner.variant, "quantity": 3}],
    }, expected=201, key=uuid4().hex)["data"]
    tid = transfer["id"]
    owner.request("POST", f"/stock-transfers/{tid}/dispatch", {}, key=uuid4().hex)
    owner.request("POST", f"/stock-transfers/{tid}/receive", {
        "items": [{"product_variant_id": owner.variant, "quantity": 3}],
    }, key=uuid4().hex)
    result = owner.request("GET", f"/stock-transfers/{tid}")["data"]
    assert result["status"] == "COMPLETED"


@pytest.mark.parametrize("resolution", ["RECEIVE", "RETURN_SOURCE", "DAMAGED", "LOST"])
def test_transfer_discrepancy_columns_match_schema(owner, resolution):
    owner.request("POST", f"/branches/{owner.branch}/inventory/adjustments", {
        "product_variant_id": owner.variant, "direction": "INCREASE", "quantity": 3,
        "reason": "Isolated reconciliation fixture",
    }, expected=201, key=uuid4().hex)
    transfer = owner.request("POST", "/stock-transfers", {
        "source_branch_id": owner.branch, "destination_branch_id": owner.destination,
        "items": [{"product_variant_id": owner.variant, "quantity": 2}],
    }, expected=201, key=uuid4().hex)["data"]
    tid = transfer["id"]
    owner.request("POST", f"/stock-transfers/{tid}/dispatch", {}, key=uuid4().hex)
    owner.request("POST", f"/stock-transfers/{tid}/receive", {
        "items": [{"product_variant_id": owner.variant, "quantity": 1}],
    }, key=uuid4().hex)
    owner.request("POST", f"/stock-transfers/{tid}/reconcile", {
        "product_variant_id": owner.variant, "quantity": 1,
        "resolution": resolution, "reason": "Audit resolution",
    }, key=uuid4().hex)
    assert owner.request("GET", f"/stock-transfers/{tid}")["data"]["status"] == "COMPLETED"


def test_editable_fields_and_staff_match_schema(owner):
    owner.request("PATCH", f"/branches/{owner.branch}", {"name": "Updated audit source", "phone": "0790000000"})
    owner.request("PATCH", f"/suppliers/{owner.supplier}", {"name": "Updated audit supplier", "notes": "Audit notes"})
    owner.request("PATCH", "/users/me", {"name": "Updated audit owner"})
    owner.request("PATCH", "/business/settings", {"business_name": "Updated audit business"})
    staff = owner.request("POST", "/users", {
        "name": "Audit Employee", "email": "staff-" + uuid4().hex + "@example.test",
        "role": "Employee", "branch_id": owner.branch, "initial_password": "Audit-staff-password!",
    }, expected=201)["data"]
    assert staff
    owner.request("PATCH", f"/products/{owner.product}", {"name": "Updated audit product"})


def test_forecast_storage_uses_real_schema(owner):
    run = owner.request("POST", "/ai/forecasts", {
        "branch_id": owner.branch, "window_days": 7, "forecast_days": 7,
    }, expected=201)["data"]
    owner.request("POST", "/ai/recommendations/generate", {"forecast_run_id": run["id"]}, expected=201)


@pytest.mark.parametrize("path,body", [
    ("/branches", {"name": "x" * 121}),
    ("/branches", {"name": "Audit invalid phone", "phone": "1" * 31}),
    ("/branches", {"name": "Audit invalid notes", "notes": "س" * 32768}),
    ("/users/me", {"name": "x" * 161}),
    ("/business/settings", {"business_name": "x" * 161}),
])
def test_requests_reject_values_longer_than_database_columns(owner, path, body):
    method = "POST" if path == "/branches" else "PATCH"
    owner.request(method, path, body, expected=400)


def test_registration_rejects_oversized_database_names(sql_app):
    API(sql_app).request("POST", "/auth/register", {
        "owner_name": "x" * 161, "business_name": "Audit oversized name",
        "email": "oversize-" + uuid4().hex + "@example.test", "password": "Audit-password-42!",
    }, expected=400)


def test_staff_and_supplier_storage_limits(owner):
    owner.request("POST", "/users", {
        "name": "x" * 161, "email": "long-staff-" + uuid4().hex + "@example.test",
        "role": "Employee", "branch_id": owner.branch, "initial_password": "Audit-password-42!",
    }, expected=400)
    owner.request("PATCH", f"/suppliers/{owner.supplier}", {"notes": "س" * 32768}, expected=400)


@pytest.mark.parametrize("path", [
    "/users/me", "/users", "/branches", "/categories", "/products", "/suppliers",
    "/purchase-orders", "/sales", "/returns", "/sale-cancellation-requests",
    "/product-requests", "/stock-transfers", "/dashboard", "/reports/summary",
    "/reports/details?kind=sales", "/reports/details?kind=inventory",
    "/reports/details?kind=branches", "/ai/forecasts", "/ai/recommendations", "/ai/decisions",
])
def test_feature_reads_against_schema(owner, path):
    assert owner.request("GET", path) is not None


def test_shared_login_counter_is_atomic(sql_app):
    key = uuid4().hex * 2

    def consume(_):
        with sql_app.app_context():
            return MySQLRateLimitStore().consume(key, limit=5, window_seconds=60)

    with ThreadPoolExecutor(max_workers=8) as pool:
        decisions = list(pool.map(consume, range(20)))
    assert sum(item.allowed for item in decisions) == 5
    with sql_app.app_context(), db.engine.connect() as connection:
        assert connection.execute(text("SELECT attempts FROM login_rate_limits WHERE bucket_key=:key"),
                                  {"key": key}).scalar_one() == 6


def test_separate_frontend_and_api_keep_login_and_csrf_working(sql_app):
    script = Path(__file__).resolve().parent.parent / "scripts/serve_frontend.py"
    spec = spec_from_file_location("local_frontend_proxy", script)
    proxy_module = module_from_spec(spec)
    spec.loader.exec_module(proxy_module)
    backend = make_server("127.0.0.1", 0, sql_app, threaded=True)
    frontend = ThreadingHTTPServer(("127.0.0.1", 0),
        proxy_module.handler_for(f"http://127.0.0.1:{backend.server_port}"))
    threads = [threading.Thread(target=server.serve_forever, daemon=True)
               for server in (backend, frontend)]
    for thread in threads:
        thread.start()
    url = f"http://127.0.0.1:{frontend.server_port}"
    session = requests.Session()
    try:
        assert session.get(url + "/", timeout=5).status_code == 200
        email = "proxy-" + uuid4().hex + "@example.test"
        password = "Isolated-proxy-test-password!"
        assert session.post(url + "/api/auth/register", json={
            "owner_name": "Proxy owner", "business_name": "Proxy business",
            "email": email, "password": password,
        }, timeout=10).status_code == 201
        assert session.post(url + "/api/auth/login", json={
            "email": email, "password": password,
        }, timeout=10).status_code == 200
        csrf = session.cookies.get("branchwise_csrf")
        assert csrf
        assert session.post(url + "/api/branches", json={"name": "Missing CSRF"}, timeout=10).status_code == 403
        headers = {"X-CSRF-Token": csrf}
        assert session.post(url + "/api/branches", json={"name": "Proxy branch"},
                            headers=headers, timeout=10).status_code == 201
        assert session.post(url + "/api/auth/logout", json={}, headers=headers, timeout=10).status_code == 200
        assert session.get(url + "/api/users/me", timeout=10).status_code == 401
    finally:
        session.close()
        for server in (frontend, backend):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=5)
