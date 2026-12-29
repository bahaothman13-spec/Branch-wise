"""Opt-in MySQL catalog persistence for BranchWise's existing authenticated APIs.

Covers products, categories, variants and the business-wide code registry.
Does not create tables, modify inventory or register any unauthenticated routes.
Restricted to local branchwise_test for this integration build.
"""
from __future__ import annotations
from contextlib import nullcontext

import json
import uuid
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.rules.category_rules import CategoryContext, CategoryData
from src.config.database import db
from src.services.product_images import KEEP, product_photo
from src.core.permissions import Role, ResourceScope, PRODUCT_CATALOG_MANAGE, PRODUCTS_VIEW
from src.rules.product_rules import CatalogCodeEntry, ProductCategoryContext, ProductData
from src.repositories.contracts import (
    CategoryListResult, ProductListResult, ProductRecord,
    ProductVariantListResult, ProductVariantRecord,
    RepositoryAuthorizationError, RepositoryConflictError,
    RepositoryNotFoundError, RepositoryPersistenceError,
    install_category_variant_repository, install_product_repository,
)
from src.rules.variant_rules import ProductVariantContext, VariantData

_PRODUCT = """SELECT id, business_id, category_id, name, product_code,
                   cost_price, selling_price, is_active, image_path
              FROM products WHERE business_id = :bid"""
_VARIANT = """SELECT id, business_id, product_id, variant_code,
                    attributes_json, is_default, override_selling_price,
                    override_cost_price, is_active
               FROM product_variants WHERE business_id = :bid"""
_CATEGORY = """SELECT id, business_id, name, is_active
                FROM categories WHERE business_id = :bid"""


def _principal(actor, *, change=False):
    p = actor.principal
    if (type(p.business_id) is not int or p.business_id < 1
            or type(actor.user_id) is not int or actor.user_id < 1):
        raise RepositoryAuthorizationError("Invalid authenticated identity.")
    required = PRODUCT_CATALOG_MANAGE if change else PRODUCTS_VIEW
    if required not in p.permissions or (change and p.role is not Role.OWNER):
        raise RepositoryAuthorizationError("Insufficient catalog privileges.")
    return p.business_id


def _guard(con, actor, *, change=False):
    bid = _principal(actor, change=change)
    query = """SELECT role, branch_id, is_active, access_version FROM users
               WHERE business_id = :bid AND id = :uid"""
    if change:
        query += " FOR UPDATE"
    row = con.execute(text(query), {"bid": bid, "uid": actor.user_id}).mappings().first()
    roles = {"OWNER": Role.OWNER, "BRANCH_MANAGER": Role.BRANCH_MANAGER, "EMPLOYEE": Role.EMPLOYEE}
    if (row is None or not row["is_active"] or roles.get(row["role"]) is not actor.principal.role
            or row["branch_id"] != actor.principal.branch_id
            or row["access_version"] != actor.access_version_at_login):
        raise RepositoryAuthorizationError("Account session is no longer current.")
    return bid


def _record_product(row):
    return ProductRecord(
        product_id=int(row["id"]), business_id=int(row["business_id"]),
        image_path=row["image_path"],
        data=ProductData(name=row["name"], product_code=row["product_code"],
                         category_id=int(row["category_id"]),
                         selling_price=Decimal(str(row["selling_price"])),
                         cost_price=Decimal(str(row["cost_price"]))),
        is_active=bool(row["is_active"]),
    )


def _record_category(row):
    return CategoryContext(category_id=int(row["id"]), name=row["name"],
                           scope=ResourceScope(int(row["business_id"]), None),
                           is_active=bool(row["is_active"]))


def _attrs(row):
    payload = row["attributes_json"]
    if payload is None:
        return {}
    return json.loads(payload) if isinstance(payload, str) else payload


def _record_variant(row):
    attrs = _attrs(row)
    return ProductVariantRecord(
        variant_id=int(row["id"]), business_id=int(row["business_id"]),
        data=VariantData(product_id=int(row["product_id"]), code=row["variant_code"],
                         size=attrs.get("size"), color=attrs.get("color"),
                         selling_price=(None if row["override_selling_price"] is None else Decimal(str(row["override_selling_price"]))),
                         cost_price=(None if row["override_cost_price"] is None else Decimal(str(row["override_cost_price"]))),
                         is_default=bool(row["is_default"])),
        is_active=bool(row["is_active"]),
    )


def _first(con, sql, values, *, lock=False):
    row = con.execute(text(sql + (" FOR UPDATE" if lock else "")), values).mappings().first()
    if row is None:
        raise RepositoryNotFoundError("Requested item does not exist in this business.")
    return row


def _sql_failure(exc):
    original = str(getattr(exc, "orig", exc)).lower()
    if isinstance(exc, IntegrityError) and ("duplicate entry" in original or "unique constraint" in original):
        raise RepositoryConflictError("A unique name or SKU already exists.") from None
    raise RepositoryPersistenceError("Catalog operation failed to persist.") from exc


def _code_busy(con, bid, code, *, skip_type=None, skip_id=None):
    row = con.execute(text("""SELECT resource_type, product_id, variant_id
            FROM catalog_code_registry WHERE business_id=:bid AND code=:code"""),
            {"bid": bid, "code": code.strip()}).mappings().first()
    if row is None:
        return False
    if skip_type == "product" and row["resource_type"] == "PRODUCT" and row["product_id"] == skip_id:
        return False
    if skip_type == "variant" and row["resource_type"] == "VARIANT" and row["variant_id"] == skip_id:
        return False
    return True


def _product(con, bid, pid, *, lock=False):
    return _first(con, _PRODUCT + " AND id=:pid", {"bid": bid, "pid": pid}, lock=lock)


def _category(con, bid, cid, *, lock=False):
    return _first(con, _CATEGORY + " AND id=:cid", {"bid": bid, "cid": cid}, lock=lock)


def _variant(con, bid, pid, vid, *, lock=False):
    return _first(con, _VARIANT + " AND product_id=:pid AND id=:vid",
                  {"bid": bid, "pid": pid, "vid": vid}, lock=lock)


def _variant_label(size, color, *, default=False):
    label = " / ".join(item for item in (size, color) if item)
    return (label or ("Default" if default else "Variant"))[:120]


class MySQLCatalogRepository:
    """Owner-only writes, branch-scoped trusted reads, atomic SKU registry sync."""

    def list_products(self, *, actor, search, category_id, is_active, limit, offset):
        bid = _principal(actor)
        where, args = ["business_id=:bid"], {"bid": bid, "limit": limit, "offset": offset}
        if search is not None:
            where.append("(name LIKE :pattern OR product_code LIKE :pattern)")
            args["pattern"] = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        if category_id is not None:
            where.append("category_id=:cid")
            args["cid"] = category_id
        if is_active is not None:
            where.append("is_active=:active")
            args["active"] = is_active
        predicate = " AND ".join(where)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                total = con.execute(text(f"SELECT COUNT(*) FROM products WHERE {predicate}"), args).scalar_one()
                rows = con.execute(text(f"""SELECT id,business_id,category_id,name,product_code,
                    cost_price,selling_price,is_active,image_path FROM products WHERE {predicate}
                    ORDER BY id LIMIT :limit OFFSET :offset"""), args).mappings().all()
            return ProductListResult(tuple(map(_record_product, rows)), int(total))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def get_product(self, *, actor, product_id):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                return _record_product(_product(con, bid, product_id))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def get_category(self, *, actor, category_id):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                row = _category(con, bid, category_id)
            return ProductCategoryContext(category_id=int(row["id"]),
                scope=ResourceScope(bid, None), is_active=bool(row["is_active"]))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def list_catalog_codes(self, *, actor):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                rows = con.execute(text("""SELECT business_id,code,resource_type,product_id,variant_id
                  FROM catalog_code_registry WHERE business_id=:bid ORDER BY id"""), {"bid": bid}).mappings().all()
            return tuple(CatalogCodeEntry(business_id=int(row["business_id"]), code=row["code"],
                     resource_type=row["resource_type"].lower(),
                     resource_id=int(row["product_id"] if row["resource_type"] == "PRODUCT" else row["variant_id"]))
                     for row in rows)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def create_product_atomic(self, *, actor, data: ProductData, image=KEEP, _con=None):
        bid = _principal(actor, change=True)
        if image is not KEEP and _con is not None:
            raise RepositoryPersistenceError("Image changes require a dedicated transaction.")
        try:
            with product_photo(bid, image) as photo, (db.engine.begin() if _con is None else nullcontext(_con)) as con:
                _guard(con, actor, change=True)
                cat = _category(con, bid, data.category_id, lock=True)
                if not cat["is_active"]:
                    raise RepositoryConflictError("Category is inactive.")
                if _code_busy(con, bid, data.product_code):
                    raise RepositoryConflictError("Product code is already used.")
                result = con.execute(text("""INSERT INTO products
                  (business_id,category_id,name,product_code,cost_price,selling_price,created_by,image_path)
                  VALUES (:bid,:cid,:name,:code,:cost,:price,:uid,:photo)"""), {
                    "photo": photo["key"],
                    "bid": bid, "cid": data.category_id, "name": data.name,
                    "code": data.product_code, "cost": str(data.cost_price),
                    "price": str(data.selling_price), "uid": actor.user_id,
                })
                pid = int(result.lastrowid)
                con.execute(text("""INSERT INTO catalog_code_registry
                    (business_id,code,resource_type,product_id)
                    VALUES (:bid,:code,'PRODUCT',:pid)"""),
                    {"bid": bid, "code": data.product_code, "pid": pid})
                # Default variant needs its own globally unique SKU.
                base = f"{data.product_code}-DEFAULT"
                default_code = base if len(base) <= 80 and not _code_busy(con, bid, base) else None
                if default_code is None:
                    default_code = f"{data.product_code[:58]}-D-{uuid.uuid4().hex[:12]}"
                inserted = con.execute(text("""INSERT INTO product_variants
                    (business_id,product_id,variant_code,variant_name,attributes_json,is_default)
                    VALUES (:bid,:pid,:code,'Default',:attrs,1)"""),
                    {"bid": bid, "pid": pid, "code": default_code, "attrs": "{}"})
                vid = int(inserted.lastrowid)
                con.execute(text("""INSERT INTO catalog_code_registry
                    (business_id,code,resource_type,variant_id)
                    VALUES (:bid,:code,'VARIANT',:vid)"""),
                    {"bid": bid, "code": default_code, "vid": vid})
                row = _product(con, bid, pid)
            return _record_product(row)
        except IntegrityError as exc:
            _sql_failure(exc)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def update_product_atomic(self, *, actor, product_id, data: ProductData, image=KEEP, _con=None):
        bid = _principal(actor, change=True)
        if image is not KEEP and _con is not None:
            raise RepositoryPersistenceError("Image changes require a dedicated transaction.")
        try:
            with product_photo(bid, image) as photo, (db.engine.begin() if _con is None else nullcontext(_con)) as con:
                _guard(con, actor, change=True)
                old = _product(con, bid, product_id, lock=True)
                cat = _category(con, bid, data.category_id, lock=True)
                if not cat["is_active"]:
                    raise RepositoryConflictError("Category is inactive.")
                if _code_busy(con, bid, data.product_code, skip_type="product", skip_id=product_id):
                    raise RepositoryConflictError("Product code is already used.")
                if image is not KEEP:
                    photo["previous"] = old["image_path"]
                    con.execute(text("""UPDATE products SET image_path=:photo
                        WHERE business_id=:bid AND id=:pid"""),
                        {"photo":photo["key"], "bid":bid, "pid":product_id})
                con.execute(text("""UPDATE products SET name=:name, product_code=:code,
                    category_id=:cid,cost_price=:cost,selling_price=:price
                    WHERE business_id=:bid AND id=:pid"""),
                    {"bid":bid,"pid":product_id,"name":data.name,"code":data.product_code,
                     "cid":data.category_id,"cost":str(data.cost_price),"price":str(data.selling_price)})
                con.execute(text("""UPDATE catalog_code_registry SET code=:code
                    WHERE business_id=:bid AND resource_type='PRODUCT' AND product_id=:pid"""),
                    {"bid":bid,"pid":product_id,"code":data.product_code})
                row = _product(con, bid, product_id)
            return _record_product(row)
        except IntegrityError as exc:
            _sql_failure(exc)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def set_product_active_atomic(self, *, actor, product_id, is_active):
        bid = _principal(actor, change=True)
        try:
            with db.engine.begin() as con:
                _guard(con, actor, change=True)
                old = _product(con, bid, product_id, lock=True)
                if is_active:
                    cat = _category(con, bid, old["category_id"])
                    if not cat["is_active"]:
                        raise RepositoryConflictError("Category is inactive.")
                con.execute(text("""UPDATE products SET is_active=:active
                    WHERE business_id=:bid AND id=:pid"""),
                    {"bid":bid,"pid":product_id,"active":is_active})
                row = _product(con, bid, product_id)
            return _record_product(row)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def list_categories(self, *, actor, is_active, limit, offset):
        bid = _principal(actor)
        predicate = "business_id=:bid" + (" AND is_active=:active" if is_active is not None else "")
        args = {"bid": bid,"active":is_active,"limit":limit,"offset":offset}
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                total = con.execute(text(f"SELECT COUNT(*) FROM categories WHERE {predicate}"), args).scalar_one()
                rows = con.execute(text(f"""SELECT id,business_id,name,is_active FROM categories
                    WHERE {predicate} ORDER BY id LIMIT :limit OFFSET :offset"""), args).mappings().all()
            return CategoryListResult(tuple(map(_record_category, rows)), int(total))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def get_category_context(self, *, actor, category_id):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                return _record_category(_category(con, bid, category_id))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def list_all_categories(self, *, actor):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                rows = con.execute(text(_CATEGORY + " ORDER BY id"), {"bid":bid}).mappings().all()
            return tuple(map(_record_category, rows))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def create_category_atomic(self, *, actor, data: CategoryData):
        bid = _principal(actor, change=True)
        try:
            with db.engine.begin() as con:
                _guard(con, actor, change=True)
                result = con.execute(text("""INSERT INTO categories(business_id,name)
                    VALUES (:bid,:name)"""), {"bid":bid,"name":data.name.strip()})
                row = _category(con, bid, int(result.lastrowid))
            return _record_category(row)
        except IntegrityError as exc:
            _sql_failure(exc)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def update_category_atomic(self, *, actor, category_id, data: CategoryData):
        bid = _principal(actor, change=True)
        try:
            with db.engine.begin() as con:
                _guard(con, actor, change=True)
                _category(con, bid, category_id, lock=True)
                con.execute(text("""UPDATE categories SET name=:name
                    WHERE business_id=:bid AND id=:cid"""),
                    {"bid":bid,"cid":category_id,"name":data.name.strip()})
                row = _category(con, bid, category_id)
            return _record_category(row)
        except IntegrityError as exc:
            _sql_failure(exc)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def set_category_active_atomic(self, *, actor, category_id, is_active):
        bid = _principal(actor, change=True)
        try:
            with db.engine.begin() as con:
                _guard(con, actor, change=True)
                _category(con, bid, category_id, lock=True)
                if not is_active:
                    count = con.execute(text("""SELECT COUNT(*) FROM products
                        WHERE business_id=:bid AND category_id=:cid AND is_active=1"""),
                        {"bid":bid,"cid":category_id}).scalar_one()
                    if count:
                        raise RepositoryConflictError("Deactivate products first.")
                con.execute(text("""UPDATE categories SET is_active=:active
                    WHERE business_id=:bid AND id=:cid"""),
                    {"bid":bid,"cid":category_id,"active":is_active})
                row = _category(con, bid, category_id)
            return _record_category(row)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def list_product_variants(self, *, actor, product_id, is_active, limit, offset):
        bid = _principal(actor)
        predicate = "business_id=:bid AND product_id=:pid" + (" AND is_active=:active" if is_active is not None else "")
        args = {"bid":bid,"pid":product_id,"active":is_active,"limit":limit,"offset":offset}
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                _product(con, bid, product_id)
                total = con.execute(text(f"SELECT COUNT(*) FROM product_variants WHERE {predicate}"), args).scalar_one()
                rows = con.execute(text(f"""SELECT id,business_id,product_id,variant_code,
                    attributes_json,is_default,override_selling_price,override_cost_price,is_active
                    FROM product_variants WHERE {predicate} ORDER BY id LIMIT :limit OFFSET :offset"""), args).mappings().all()
            return ProductVariantListResult(tuple(map(_record_variant,rows)), int(total))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def get_product_variant(self, *, actor, product_id, variant_id):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                return _record_variant(_variant(con,bid,product_id,variant_id))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def list_product_variant_contexts(self, *, actor, product_id):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                _product(con,bid,product_id)
                rows = con.execute(text(_VARIANT + " AND product_id=:pid ORDER BY id"),
                                   {"bid":bid,"pid":product_id}).mappings().all()
            return tuple(ProductVariantContext(variant_id=int(r["id"]), product_id=product_id,
                         scope=ResourceScope(bid,None), is_default=bool(r["is_default"]))
                         for r in rows)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def catalog_code_exists(self, *, actor, code, exclude_resource_type=None, exclude_resource_id=None):
        bid = _principal(actor)
        try:
            with db.engine.connect() as con:
                _guard(con, actor)
                return bool(_code_busy(con, bid, code,
                    skip_type=exclude_resource_type, skip_id=exclude_resource_id))
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def create_variant_atomic(self, *, actor, data: VariantData, _con=None):
        bid = _principal(actor, change=True)
        try:
            with (db.engine.begin() if _con is None else nullcontext(_con)) as con:
                _guard(con, actor, change=True)
                _product(con,bid,data.product_id,lock=True)
                if _code_busy(con,bid,data.code):
                    raise RepositoryConflictError("SKU already used.")
                if data.is_default:
                    con.execute(text("""UPDATE product_variants SET is_default=0
                        WHERE business_id=:bid AND product_id=:pid AND is_default=1"""),
                        {"bid":bid,"pid":data.product_id})
                rowid = con.execute(text("""INSERT INTO product_variants
                    (business_id,product_id,variant_code,variant_name,attributes_json,
                     is_default,override_selling_price,override_cost_price)
                    VALUES (:bid,:pid,:code,:name,:attrs,:default,:price,:cost)"""),
                    {"bid":bid,"pid":data.product_id,"code":data.code,
                     "name":_variant_label(data.size,data.color,default=data.is_default),
                     "attrs":json.dumps({"size":data.size,"color":data.color}),
                     "default":data.is_default,"price":str(data.selling_price) if data.selling_price is not None else None,
                     "cost":str(data.cost_price) if data.cost_price is not None else None}).lastrowid
                con.execute(text("""INSERT INTO catalog_code_registry
                     (business_id,code,resource_type,variant_id) VALUES(:bid,:code,'VARIANT',:vid)"""),
                    {"bid":bid,"code":data.code,"vid":int(rowid)})
                record = _variant(con,bid,data.product_id,int(rowid))
            return _record_variant(record)
        except IntegrityError as exc:
            _sql_failure(exc)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def update_variant_atomic(self, *, actor, product_id, variant_id, data: VariantData, _con=None):
        bid = _principal(actor, change=True)
        if data.product_id != product_id:
            raise RepositoryConflictError("Variant's product cannot be changed.")
        try:
            with (db.engine.begin() if _con is None else nullcontext(_con)) as con:
                _guard(con,actor,change=True)
                _product(con,bid,product_id,lock=True)
                current = _variant(con,bid,product_id,variant_id,lock=True)
                if _code_busy(con,bid,data.code,skip_type="variant",skip_id=variant_id):
                    raise RepositoryConflictError("SKU already used.")
                # Maintain exactly one default per product. Do not permit a
                # former default to become non-default without a replacement.
                if current["is_default"] and not data.is_default:
                    raise RepositoryConflictError("Choose another default variant first.")
                if data.is_default and not current["is_default"]:
                    con.execute(text("""UPDATE product_variants SET is_default=0
                        WHERE business_id=:bid AND product_id=:pid AND is_default=1"""),
                        {"bid":bid,"pid":product_id})
                con.execute(text("""UPDATE product_variants SET variant_code=:code,
                    variant_name=:name,attributes_json=:attrs,is_default=:default,
                    override_selling_price=:price,override_cost_price=:cost
                    WHERE business_id=:bid AND product_id=:pid AND id=:vid"""),
                    {"bid":bid,"pid":product_id,"vid":variant_id,"code":data.code,
                     "name":_variant_label(data.size,data.color,default=data.is_default),
                     "attrs":json.dumps({"size":data.size,"color":data.color}),
                     "default":data.is_default,"price":str(data.selling_price) if data.selling_price is not None else None,
                     "cost":str(data.cost_price) if data.cost_price is not None else None})
                con.execute(text("""UPDATE catalog_code_registry SET code=:code
                    WHERE business_id=:bid AND resource_type='VARIANT' AND variant_id=:vid"""),
                    {"bid":bid,"code":data.code,"vid":variant_id})
                record = _variant(con,bid,product_id,variant_id)
            return _record_variant(record)
        except IntegrityError as exc:
            _sql_failure(exc)
        except SQLAlchemyError as exc:
            _sql_failure(exc)

    def set_variant_active_atomic(self, *, actor, product_id, variant_id, is_active):
        bid = _principal(actor, change=True)
        try:
            with db.engine.begin() as con:
                _guard(con,actor,change=True)
                _product(con,bid,product_id,lock=True)
                old = _variant(con,bid,product_id,variant_id,lock=True)
                if not is_active and old["is_default"]:
                    raise RepositoryConflictError("Default variant cannot be deactivated.")
                con.execute(text("""UPDATE product_variants SET is_active=:active
                    WHERE business_id=:bid AND product_id=:pid AND id=:vid"""),
                    {"bid":bid,"pid":product_id,"vid":variant_id,"active":is_active})
                row = _variant(con,bid,product_id,variant_id)
            return _record_variant(row)
        except SQLAlchemyError as exc:
            _sql_failure(exc)


def install_local_mysql_catalog(app):
    """Explicit local-only opt-in, existing schema only, no automatic migrations."""
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if (url.drivername != "mysql+mysqlconnector" or url.database != "branchwise"
            or app.config.get("APP_ENV") != "development"):
        raise ValueError("MySQL catalog adapter is restricted to branchwise development.")
    if app.extensions.get("branchwise.user_repository") is None:
        raise ValueError("Install authenticated MySQL repositories first.")
    repository = MySQLCatalogRepository()
    install_product_repository(app, repository)
    install_category_variant_repository(app, repository)
    return app
