"""MySQL-backed BranchWise auth + session adapters for local integration tests.

Designed for the reconciled 36-table `branchwise` schema including the
`auth_sessions.csrf_token_digest` column. Never auto-creates SQL tables.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.engine import make_url

from src.core.auth_workflows import (
    AuthAccount, AuthPersistenceError, DuplicateEmailError,
    install_auth_repository,
)
from src.config.database import db
from src.core.permissions import AuthenticatedPrincipal, ROLE_PERMISSIONS, Role
from src.core.rate_limiting import RateLimitDecision, install_login_rate_limiter
from src.core.session_auth import SessionRecord, TrustedSessionUser, install_session_auth


_DB_ROLE_MAP = {
    "OWNER": Role.OWNER,
    "BRANCH_MANAGER": Role.BRANCH_MANAGER,
    "EMPLOYEE": Role.EMPLOYEE,
}


def _now_mysql_utc():
    """Naive UTC for MySQL DATETIME; application timestamps stay UTC-aware."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_naive_utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("Expected an aware session expiration time.")
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _trusted_principal(row):
    role = _DB_ROLE_MAP.get(row["role"])
    if role is None:
        raise AuthPersistenceError("Unsupported persisted user role.")
    return AuthenticatedPrincipal(
        role=role,
        business_id=int(row["business_id"]),
        branch_id=(int(row["branch_id"]) if row["branch_id"] is not None else None),
        permissions=ROLE_PERMISSIONS[role],
    )


_SELECT_ACCOUNT = text("""
    SELECT u.id, u.business_id, u.branch_id, u.role,
           u.password_hash, u.access_version, u.is_active,
           (SELECT COUNT(*) FROM branches AS b WHERE b.business_id = u.business_id)
             AS business_branch_count
    FROM users AS u
    WHERE u.email = :email
    LIMIT 1
""")

_SELECT_TRUSTED_USER = text("""
    SELECT u.id, u.business_id, u.branch_id, u.role,
           u.access_version, u.is_active
    FROM users AS u
    WHERE u.id = :user_id
    LIMIT 1
""")


class MySQLAuthRepository:
    """Durable account repository. Atomic business+owner registration."""

    is_persistent = True

    def find_user_by_email(self, email: str) -> Optional[AuthAccount]:
        try:
            with db.engine.connect() as connection:
                row = connection.execute(_SELECT_ACCOUNT, {"email": email}).mappings().first()
        except SQLAlchemyError as exc:
            raise AuthPersistenceError("Account lookup failed.") from exc
        if row is None:
            return None
        return AuthAccount(
            user_id=int(row["id"]),
            password_hash=row["password_hash"],
            access_version=int(row["access_version"]),
            is_active=bool(row["is_active"]),
            is_deleted=False,  # users schema has no soft-delete column.
            principal=_trusted_principal(row),
            business_branch_count=int(row["business_branch_count"]),
        )

    def register_owner_and_business_atomic(
        self, *, owner_name: str, business_name: str, email: str, password_hash: str
    ) -> None:
        try:
            with db.engine.begin() as connection:
                result = connection.execute(
                    text("INSERT INTO businesses (name) VALUES (:name)"),
                    {"name": business_name},
                )
                business_id = int(result.lastrowid)
                connection.execute(
                    text("""
                      INSERT INTO users
                        (business_id, branch_id, full_name, email,
                         password_hash, role, created_by)
                      VALUES
                        (:business_id, NULL, :owner_name, :email,
                         :password_hash, 'OWNER', NULL)
                    """),
                    {
                        "business_id": business_id,
                        "owner_name": owner_name,
                        "email": email,
                        "password_hash": password_hash,
                    },
                )
        except IntegrityError as exc:
            # Do not misreport an unrelated unique/FK constraint as duplicate email.
            if "uq_users_email" in str(getattr(exc, "orig", exc)):
                raise DuplicateEmailError("Email already registered.") from None
            raise AuthPersistenceError("Registration could not be saved.") from exc
        except SQLAlchemyError as exc:
            raise AuthPersistenceError("Registration could not be saved.") from exc


def load_mysql_trusted_user(user_id: int) -> Optional[TrustedSessionUser]:
    with db.engine.connect() as connection:
        row = connection.execute(
            _SELECT_TRUSTED_USER, {"user_id": user_id}
        ).mappings().first()
    if row is None:
        return None
    return TrustedSessionUser(
        user_id=int(row["id"]),
        access_version=int(row["access_version"]),
        is_active=bool(row["is_active"]),
        is_deleted=False,
        principal=_trusted_principal(row),
    )


class MySQLSessionStore:
    """Shared, revocable sessions. Only binary SHA-256 digests are persisted."""

    is_persistent = True
    is_shared = True

    def get(self, token_digest: str) -> Optional[SessionRecord]:
        with db.engine.connect() as connection:
            row = connection.execute(
                text("""
                    SELECT user_id, access_version_at_login,
                           expires_at, csrf_token_digest
                    FROM auth_sessions
                    WHERE session_token_hash = :digest AND revoked_at IS NULL
                    LIMIT 1
                """),
                {"digest": bytes.fromhex(token_digest)},
            ).mappings().first()
        if row is None:
            return None
        expires_at = row["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return SessionRecord(
            user_id=int(row["user_id"]),
            access_version_at_login=int(row["access_version_at_login"]),
            expires_at=expires_at,
            csrf_token_digest=row["csrf_token_digest"],
        )

    def put(self, token_digest: str, record: SessionRecord) -> None:
        # Lock current user row; issue session only for an active account whose
        # access_version still matches the credential-verified snapshot.
        with db.engine.begin() as connection:
            row = connection.execute(
                text("""
                    SELECT business_id FROM users
                    WHERE id = :user_id AND is_active = 1
                      AND access_version = :access_version
                    FOR UPDATE
                """),
                {
                    "user_id": record.user_id,
                    "access_version": record.access_version_at_login,
                },
            ).mappings().first()
            if row is None:
                raise AuthPersistenceError("Account changed during login.")
            connection.execute(
                text("""
                    INSERT INTO auth_sessions
                        (business_id, user_id, session_token_hash,
                         csrf_token_digest, access_version_at_login,
                         created_at, expires_at)
                    VALUES
                        (:business_id, :user_id, :digest,
                         :csrf_digest, :access_version,
                         :created_at, :expires_at)
                """),
                {
                    "business_id": int(row["business_id"]),
                    "user_id": record.user_id,
                    "digest": bytes.fromhex(token_digest),
                    "csrf_digest": record.csrf_token_digest,
                    "access_version": record.access_version_at_login,
                    "created_at": _now_mysql_utc(),
                    "expires_at": _as_naive_utc(record.expires_at),
                },
            )

    def delete(self, token_digest: str) -> None:
        with db.engine.begin() as connection:
            connection.execute(
                text("""
                    UPDATE auth_sessions SET revoked_at = :revoked_at
                    WHERE session_token_hash = :digest AND revoked_at IS NULL
                """),
                {"revoked_at": _now_mysql_utc(), "digest": bytes.fromhex(token_digest)},
            )


class LocalOnlyRateLimitStore:
    """Atomic within one process; NOT persistent or suitable for production."""

    def __init__(self):
        self._lock = threading.Lock()
        self._buckets = {}

    def consume(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        now = time.monotonic()
        with self._lock:
            count, expires_at = self._buckets.get(key, (0, now + window_seconds))
            if now >= expires_at:
                count, expires_at = 0, now + window_seconds
            count += 1
            self._buckets[key] = (count, expires_at)
        allowed = count <= limit
        return RateLimitDecision(
            allowed=allowed,
            remaining=max(limit - count, 0),
            retry_after_seconds=0 if allowed else max(1, int(expires_at - now + 0.999)),
        )


def install_local_mysql_auth(app):
    """Opt-in only. Scope is strictly the local branchwise_test database."""
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if url.drivername != "mysql+mysqlconnector" or url.database != "branchwise":
        raise ValueError("This local integration runner only supports branchwise on MySQL.")
    if app.config.get("APP_ENV") != "development":
        raise ValueError("This integration runner is not for staging or production.")
    key = app.config.get("SECRET_KEY")
    if isinstance(key, str):
        secret = key.encode("utf-8")
    elif isinstance(key, bytes):
        secret = key
    else:
        secret = b""
    if len(secret) < 32:
        raise ValueError("Set a random SECRET_KEY with at least 32 bytes in backend/.env.")

    install_auth_repository(app, MySQLAuthRepository())
    install_session_auth(app, MySQLSessionStore(), load_mysql_trusted_user)
    # Local single-process demo limiter only; replace with shared Redis/MySQL
    # atomic rate limiting before production deployment.
    limiter_key = hmac.new(secret, b"branchwise:local:login-rate-limit:v1", hashlib.sha256).digest()
    install_login_rate_limiter(app, LocalOnlyRateLimitStore(), limiter_key)
    return app
