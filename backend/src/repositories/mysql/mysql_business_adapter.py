"""Owner-only transactional business settings backed by MySQL (local test DB)."""
from __future__ import annotations

import json
import uuid
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from src.rules.account_settings_rules import BusinessSettingsRecord
from src.config.database import db
from src.core.permissions import Role, BUSINESS_SETTINGS_MANAGE
from src.repositories.contracts import (
    RepositoryAuthorizationError, RepositoryNotFoundError,
    RepositoryPersistenceError, RepositoryConflictError,
    install_business_settings_repository,
)


def _owner(con, actor, *, write=False):
    p = actor.principal
    if (p.role is not Role.OWNER or BUSINESS_SETTINGS_MANAGE not in p.permissions
            or type(p.business_id) is not int or p.business_id <= 0):
        raise RepositoryAuthorizationError("Owner permissions required.")
    sql = """SELECT role, branch_id, access_version, is_active FROM users
           WHERE business_id=:bid AND id=:uid"""
    if write:
        sql += " FOR UPDATE"
    row = con.execute(text(sql), {"bid":p.business_id,"uid":actor.user_id}).mappings().first()
    if (row is None or row["role"] != "OWNER" or row["branch_id"] is not None
            or not row["is_active"] or row["access_version"] != actor.access_version_at_login):
        raise RepositoryAuthorizationError("Owner session is no longer valid.")
    return p.business_id


def _read(con, bid):
    row = con.execute(text("""SELECT b.id,b.name,
        COALESCE(NULLIF(b.contact_email,''),u.email) AS email
        FROM businesses b JOIN users u ON u.business_id=b.id AND u.role='OWNER'
        WHERE b.id=:bid"""), {"bid":bid}).mappings().first()
    if row is None:
        raise RepositoryNotFoundError("Business not found.")
    return BusinessSettingsRecord(business_id=int(row["id"]),
                                  business_name=row["name"], email=row["email"])


class MySQLBusinessSettingsRepository:
    def get_own_business_settings(self, *, actor):
        try:
            with db.engine.connect() as con:
                bid = _owner(con,actor)
                return _read(con,bid)
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Business settings lookup failed.") from exc

    def update_own_business_settings_atomic(self, *, actor, data):
        try:
            with db.engine.begin() as con:
                bid = _owner(con,actor,write=True)
                before = _read(con,bid)
                changes = dict(data.changes)
                if "business_name" in changes:
                    con.execute(text("UPDATE businesses SET name=:name WHERE id=:bid"),
                        {"bid":bid,"name":changes["business_name"].strip()})
                if "email" in changes:
                    con.execute(text("UPDATE businesses SET contact_email=:email WHERE id=:bid"),
                        {"bid":bid,"email":changes["email"].strip().lower()})
                con.execute(text("""INSERT INTO audit_logs
                    (business_id,actor_user_id,event_key,action,entity_type,entity_id,event_data_json)
                    VALUES(:bid,:uid,:key,'BUSINESS_SETTINGS_UPDATE','BUSINESS',:bid,:data)"""),
                    {"bid":bid,"uid":actor.user_id,"key":uuid.uuid4().hex,
                     "data":json.dumps({"changed_fields":sorted(changes)})})
                return _read(con,bid)
        except IntegrityError as exc:
            raise RepositoryConflictError("Business settings conflict.") from exc
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Business settings update failed.") from exc


def install_local_mysql_business_settings(app):
    url=make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if (url.drivername != "mysql+mysqlconnector" or url.database != "branchwise"
            or app.config.get("APP_ENV") != "development"):
        raise ValueError("Business settings adapter is restricted to branchwise development.")
    install_business_settings_repository(app,MySQLBusinessSettingsRepository())
    return app
