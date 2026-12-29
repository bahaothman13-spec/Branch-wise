"""Opt-in MySQL UserRepository for local BranchWise integration.

Scope: branchwise_test, development only. All business and actor IDs come from
trusted authentication context. Writes use transactions and tenant-scoped SQL.
"""
from __future__ import annotations

import json
import uuid

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.rules.account_settings_rules import AccountRecord
from src.config.database import db
from src.core.permissions import Role, USERS_MANAGE
from src.repositories.contracts import (
    AccountProfileUpdateData,
    RepositoryAuthorizationError,
    RepositoryConflictError,
    RepositoryNotFoundError,
    RepositoryPersistenceError,
    UserCreateData,
    UserRecord,
    install_user_repository,
)

_DB_ROLES = {
    "OWNER": Role.OWNER,
    "BRANCH_MANAGER": Role.BRANCH_MANAGER,
    "EMPLOYEE": Role.EMPLOYEE,
}
_ROLE_TO_DB = {value: key for key, value in _DB_ROLES.items()}

_USER_FIELDS = """
    SELECT id, business_id, branch_id, full_name, email, password_hash,
           role, is_active, access_version
    FROM users
"""


def _scope(actor):
    business_id = actor.principal.business_id
    user_id = actor.user_id
    if (
        type(business_id) is not int or business_id <= 0
        or type(user_id) is not int or user_id <= 0
    ):
        raise RepositoryAuthorizationError("Invalid authenticated session.")
    return business_id, user_id


def _user_record(row):
    return UserRecord(
        user_id=int(row["id"]),
        business_id=int(row["business_id"]),
        branch_id=None if row["branch_id"] is None else int(row["branch_id"]),
        full_name=row["full_name"],
        email=row["email"],
        role=_DB_ROLES[row["role"]],
        is_active=bool(row["is_active"]),
        access_version=int(row["access_version"]),
    )


def _account_record(row):
    return AccountRecord(
        user_id=int(row["id"]),
        business_id=int(row["business_id"]),
        name=row["full_name"],
        email=row["email"],
        role=_DB_ROLES[row["role"]],
        branch_id=None if row["branch_id"] is None else int(row["branch_id"]),
        is_active=bool(row["is_active"]),
        password_hash=row["password_hash"],
    )


def _current_actor(con, actor, *, lock):
    bid, uid = _scope(actor)
    sql = _USER_FIELDS + " WHERE business_id = :bid AND id = :uid"
    if lock:
        sql += " FOR UPDATE"
    row = con.execute(text(sql), {"bid": bid, "uid": uid}).mappings().first()
    if (
        row is None or not row["is_active"]
        or row["role"] not in _DB_ROLES
        or _DB_ROLES[row["role"]] is not actor.principal.role
        or row["branch_id"] != actor.principal.branch_id
        or int(row["access_version"]) != actor.access_version_at_login
    ):
        raise RepositoryAuthorizationError("The authenticated account changed.")
    return row


def _owner(con, actor):
    if actor.principal.role is not Role.OWNER or USERS_MANAGE not in actor.principal.permissions:
        raise RepositoryAuthorizationError("Owner required.")
    row = _current_actor(con, actor, lock=True)
    if row["role"] != "OWNER" or row["branch_id"] is not None:
        raise RepositoryAuthorizationError("Owner required.")
    return row


def _staff(con, bid, uid):
    row = con.execute(text(
        _USER_FIELDS + " WHERE business_id = :bid AND id = :uid AND role <> 'OWNER' FOR UPDATE"
    ), {"bid": bid, "uid": uid}).mappings().first()
    if row is None:
        raise RepositoryNotFoundError("Staff account not found.")
    return row


def _active_branch(con, bid, branch_id):
    row = con.execute(text("""
        SELECT id FROM branches
        WHERE business_id = :bid AND id = :branch_id AND is_active = 1
        FOR UPDATE
    """), {"bid": bid, "branch_id": branch_id}).first()
    if row is None:
        raise RepositoryConflictError("Target branch not found or inactive.")


def _account_audit(con, bid, target, actor, action, *, old=None, new=None):
    con.execute(text("""
        INSERT INTO user_account_audit
        (business_id, target_user_id, changed_by_user_id, action,
         old_values_json, new_values_json)
        VALUES (:bid, :target, :actor, :action, :old_values, :new_values)
    """), {
        "bid": bid, "target": target, "actor": actor, "action": action,
        "old_values": json.dumps(old) if old is not None else None,
        "new_values": json.dumps(new) if new is not None else None,
    })


def _revoke_sessions(con, bid, uid):
    con.execute(text("""
        UPDATE auth_sessions SET revoked_at = UTC_TIMESTAMP(6)
        WHERE business_id = :bid AND user_id = :uid AND revoked_at IS NULL
    """), {"bid": bid, "uid": uid})


def _db_error(exc, *, duplicate_email=False):
    original = str(getattr(exc, "orig", exc))
    if duplicate_email and "uq_users_email" in original:
        raise RepositoryConflictError("Email already exists.") from None
    raise RepositoryPersistenceError("User operation could not be saved.") from exc


class MySQLUserRepository:
    """Implements every UserRepository method with real MySQL transactions."""

    def list_users(self, *, actor):
        bid, _ = _scope(actor)
        if actor.principal.role is not Role.OWNER or USERS_MANAGE not in actor.principal.permissions:
            raise RepositoryAuthorizationError("Owner required.")
        try:
            with db.engine.connect() as con:
                # Also enforce current Owner state (not just a cached permission).
                own = _current_actor(con, actor, lock=False)
                if own["role"] != "OWNER":
                    raise RepositoryAuthorizationError("Owner required.")
                rows = con.execute(text(
                    _USER_FIELDS + " WHERE business_id = :bid AND role <> 'OWNER' ORDER BY id"
                ), {"bid": bid}).mappings().all()
            return tuple(_user_record(row) for row in rows)
        except SQLAlchemyError as exc:
            _db_error(exc)

    def get_own_account(self, *, actor):
        try:
            with db.engine.connect() as con:
                row = _current_actor(con, actor, lock=False)
            return _account_record(row)
        except SQLAlchemyError as exc:
            _db_error(exc)

    def update_own_profile_atomic(self, *, actor, data: AccountProfileUpdateData):
        bid, uid = _scope(actor)
        try:
            with db.engine.begin() as con:
                existing = _current_actor(con, actor, lock=True)
                changes = dict(data.changes)
                updates = []
                params = {"bid": bid, "uid": uid}
                if "name" in changes:
                    updates.append("full_name = :full_name")
                    params["full_name"] = changes["name"].strip()
                if "email" in changes:
                    updates.append("email = :email")
                    params["email"] = changes["email"].strip().lower()
                if updates:
                    con.execute(text(
                        "UPDATE users SET " + ", ".join(updates)
                        + " WHERE business_id = :bid AND id = :uid"
                    ), params)
                    # Generic append-only audit: no password, tokens, or raw credentials.
                    con.execute(text("""
                        INSERT INTO audit_logs
                          (business_id, actor_user_id, event_key, action,
                           entity_type, entity_id, event_data_json)
                        VALUES (:bid, :uid, :event_key, 'PROFILE_UPDATE',
                                'USER', :uid, :payload)
                    """), {
                        "bid": bid, "uid": uid, "event_key": uuid.uuid4().hex,
                        "payload": json.dumps({"changed_fields": sorted(changes)}),
                    })
                updated = con.execute(text(
                    _USER_FIELDS + " WHERE business_id = :bid AND id = :uid"
                ), {"bid": bid, "uid": uid}).mappings().one()
            return _account_record(updated)
        except IntegrityError as exc:
            _db_error(exc, duplicate_email=True)
        except SQLAlchemyError as exc:
            _db_error(exc)

    def create_user_atomic(self, *, actor, data: UserCreateData):
        bid, uid = _scope(actor)
        try:
            with db.engine.begin() as con:
                _owner(con, actor)
                _active_branch(con, bid, data.branch_id)
                result = con.execute(text("""
                    INSERT INTO users
                        (business_id, branch_id, full_name, email,
                         password_hash, role, created_by)
                    VALUES (:bid, :branch_id, :full_name, :email,
                            :password_hash, :role, :actor)
                """), {
                    "bid": bid, "branch_id": data.branch_id,
                    "full_name": data.full_name.strip(), "email": data.email.strip().lower(),
                    "password_hash": data.password_hash,
                    "role": _ROLE_TO_DB[data.role], "actor": uid,
                })
                new_id = int(result.lastrowid)
                _account_audit(con, bid, new_id, uid, "CREATE", new={
                    "role": _ROLE_TO_DB[data.role], "branch_id": data.branch_id,
                    "is_active": True,
                })
                created = con.execute(text(
                    _USER_FIELDS + " WHERE business_id = :bid AND id = :uid"
                ), {"bid": bid, "uid": new_id}).mappings().one()
            return _user_record(created)
        except IntegrityError as exc:
            _db_error(exc, duplicate_email=True)
        except SQLAlchemyError as exc:
            _db_error(exc)

    def set_user_active_atomic(self, *, actor, user_id: int, is_active: bool):
        bid, uid = _scope(actor)
        try:
            with db.engine.begin() as con:
                _owner(con, actor)
                target = _staff(con, bid, user_id)
                old_active = bool(target["is_active"])
                if is_active != old_active:
                    if is_active:
                        _active_branch(con, bid, target["branch_id"])
                    con.execute(text("""
                        UPDATE users SET is_active = :active,
                            access_version = access_version + 1
                        WHERE business_id = :bid AND id = :target
                    """), {"active": is_active, "bid": bid, "target": user_id})
                    _account_audit(con, bid, user_id, uid,
                        "ACTIVATE" if is_active else "DEACTIVATE",
                        old={"is_active": old_active}, new={"is_active": is_active})
                    _revoke_sessions(con, bid, user_id)
                updated = con.execute(text(
                    _USER_FIELDS + " WHERE business_id = :bid AND id = :uid"
                ), {"bid": bid, "uid": user_id}).mappings().one()
            return _user_record(updated)
        except SQLAlchemyError as exc:
            _db_error(exc)

    def assign_user_atomic(self, *, actor, user_id: int, role: Role, branch_id: int):
        bid, uid = _scope(actor)
        if role not in (Role.BRANCH_MANAGER, Role.EMPLOYEE):
            raise RepositoryAuthorizationError("Cannot assign Owner role.")
        try:
            with db.engine.begin() as con:
                _owner(con, actor)
                target = _staff(con, bid, user_id)
                _active_branch(con, bid, branch_id)
                old_role, old_branch = target["role"], target["branch_id"]
                new_role = _ROLE_TO_DB[role]
                if old_role != new_role or old_branch != branch_id:
                    con.execute(text("""
                        UPDATE users SET role = :role, branch_id = :branch_id,
                                         access_version = access_version + 1
                        WHERE business_id = :bid AND id = :target
                    """), {
                        "role": new_role, "branch_id": branch_id,
                        "bid": bid, "target": user_id,
                    })
                    if old_role != new_role:
                        _account_audit(con, bid, user_id, uid, "ROLE_CHANGE",
                                       old={"role": old_role}, new={"role": new_role})
                    if old_branch != branch_id:
                        _account_audit(con, bid, user_id, uid, "BRANCH_CHANGE",
                                       old={"branch_id": old_branch},
                                       new={"branch_id": branch_id})
                    _revoke_sessions(con, bid, user_id)
                updated = con.execute(text(
                    _USER_FIELDS + " WHERE business_id = :bid AND id = :uid"
                ), {"bid": bid, "uid": user_id}).mappings().one()
            return _user_record(updated)
        except SQLAlchemyError as exc:
            _db_error(exc)

    def change_own_password_atomic(self, *, actor, new_password_hash: str):
        bid, uid = _scope(actor)
        if not isinstance(new_password_hash, str) or not new_password_hash:
            raise RepositoryPersistenceError("Invalid replacement credential hash.")
        try:
            with db.engine.begin() as con:
                _current_actor(con, actor, lock=True)
                con.execute(text("""
                    UPDATE users SET password_hash = :password_hash,
                        last_password_changed_at = UTC_TIMESTAMP(6),
                        access_version = access_version + 1
                    WHERE business_id = :bid AND id = :uid
                """), {"password_hash": new_password_hash, "bid": bid, "uid": uid})
                _account_audit(con, bid, uid, uid, "PASSWORD_CHANGE")
                _revoke_sessions(con, bid, uid)
        except SQLAlchemyError as exc:
            _db_error(exc)


def install_local_mysql_users(app):
    """Enable real user persistence on branchwise in development only."""
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if (url.drivername != "mysql+mysqlconnector" or url.database != "branchwise"
            or app.config.get("APP_ENV") != "development"):
        raise ValueError("User adapter is restricted to local branchwise development.")
    if app.extensions.get("branchwise.branch_repository") is None:
        raise ValueError("Install MySQL branch repository before the user repository.")
    install_user_repository(app, MySQLUserRepository())
    return app
