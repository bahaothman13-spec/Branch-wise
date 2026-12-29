"""MySQL BranchRepository for BranchWise local integration (branchwise_test only).

Explicit opt-in. Uses authenticated server-side actor identity for tenant/creator.
No schema creation and no arbitrary SQL from request values.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.config.database import db
from src.core.permissions import Role, BRANCHES_MANAGE
from src.repositories.contracts import (
    BranchRecord,
    BranchCreateData,
    BranchUpdateData,
    RepositoryAuthorizationError,
    RepositoryConflictError,
    RepositoryNotFoundError,
    RepositoryPersistenceError,
    install_branch_repository,
)

_SELECT = """
 SELECT id, business_id, name, address, phone, notes, is_active, created_by
 FROM branches WHERE business_id = :business_id
"""


def _require_owner(actor):
    principal = actor.principal
    if (
        principal.role is not Role.OWNER
        or BRANCHES_MANAGE not in principal.permissions
        or type(principal.business_id) is not int
        or principal.business_id < 1
        or type(actor.user_id) is not int
        or actor.user_id < 1
    ):
        raise RepositoryAuthorizationError("Owner required.")
    return principal.business_id, actor.user_id


def _record(row):
    return BranchRecord(
        branch_id=int(row["id"]), business_id=int(row["business_id"]),
        name=row["name"], address=row["address"], phone=row["phone"],
        notes=row["notes"], is_active=bool(row["is_active"]),
        created_by=int(row["created_by"]),
    )


class MySQLBranchRepository:
    """Tenant-safe, transactional branch management operations."""

    def list_branches(self, *, actor):
        business_id, _ = _require_owner(actor)
        try:
            with db.engine.connect() as con:
                rows = con.execute(
                    text(_SELECT + " ORDER BY id"), {"business_id": business_id}
                ).mappings().all()
            return tuple(map(_record, rows))
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Could not load branches.") from exc

    def get_branch(self, *, actor, branch_id):
        business_id, _ = _require_owner(actor)
        try:
            with db.engine.connect() as con:
                row = con.execute(
                    text(_SELECT + " AND id = :id LIMIT 1"),
                    {"business_id": business_id, "id": branch_id},
                ).mappings().first()
            if row is None:
                raise RepositoryNotFoundError("Branch not found.")
            return _record(row)
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Could not load branch.") from exc

    def create_branch_atomic(self, *, actor, data: BranchCreateData):
        business_id, user_id = _require_owner(actor)
        try:
            with db.engine.begin() as con:
                # Ensure creator still belongs to this tenant and is an active Owner.
                owner = con.execute(text("""
                    SELECT id FROM users
                    WHERE id = :user_id AND business_id = :business_id
                      AND role = 'OWNER' AND is_active = 1
                    FOR UPDATE
                """), {"business_id": business_id, "user_id": user_id}).first()
                if owner is None:
                    raise RepositoryAuthorizationError("Owner account is not active.")
                inserted = con.execute(text("""
                    INSERT INTO branches (business_id, name, address, phone, notes, created_by)
                    VALUES (:business_id, :name, :address, :phone, :notes, :user_id)
                """), {
                    "business_id": business_id, "name": data.name.strip(),
                    "address": data.address, "phone": data.phone,
                    "notes": data.notes, "user_id": user_id,
                })
                new_id = int(inserted.lastrowid)
                row = con.execute(text(_SELECT + " AND id = :id"), {
                    "business_id": business_id, "id": new_id,
                }).mappings().one()
            return _record(row)
        except IntegrityError as exc:
            # Duplicate name is an expected conflict. Other integrity failures
            # indicate a broken persistence invariant, not a user conflict.
            if "uq_branches_business_name" in str(getattr(exc, "orig", exc)):
                raise RepositoryConflictError("Branch name already exists.") from None
            raise RepositoryPersistenceError("Could not create branch.") from exc
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Could not create branch.") from exc

    def update_branch_atomic(self, *, actor, branch_id, data: BranchUpdateData):
        business_id, _ = _require_owner(actor)
        try:
            with db.engine.begin() as con:
                existing = con.execute(text(_SELECT + " AND id = :id FOR UPDATE"), {
                    "business_id": business_id, "id": branch_id,
                }).mappings().first()
                if existing is None:
                    raise RepositoryNotFoundError("Branch not found.")
                changes = dict(data.changes)
                parts = []
                params = {"business_id": business_id, "id": branch_id}
                for key in ("name", "address", "phone", "notes"):
                    if key in changes:
                        parts.append(key + " = :" + key)
                        params[key] = changes[key].strip() if key == "name" else changes[key]
                con.execute(text("UPDATE branches SET " + ", ".join(parts) +
                                 " WHERE business_id = :business_id AND id = :id"), params)
                row = con.execute(text(_SELECT + " AND id = :id"), params).mappings().one()
            return _record(row)
        except IntegrityError as exc:
            if "uq_branches_business_name" in str(getattr(exc, "orig", exc)):
                raise RepositoryConflictError("Branch name already exists.") from None
            raise RepositoryPersistenceError("Could not update branch.") from exc
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Could not update branch.") from exc

    def deactivate_branch_atomic(self, *, actor, branch_id):
        business_id, _ = _require_owner(actor)
        try:
            with db.engine.begin() as con:
                existing = con.execute(text(_SELECT + " AND id = :id FOR UPDATE"), {
                    "business_id": business_id, "id": branch_id,
                }).mappings().first()
                if existing is None:
                    raise RepositoryNotFoundError("Branch not found.")
                # Do not disable a branch that still has active staff assigned.
                # Staff must be moved/deactivated first to prevent stranded access.
                active_staff = con.execute(text("""
                    SELECT id FROM users WHERE business_id = :business_id
                      AND branch_id = :id AND is_active = 1 LIMIT 1
                """), {"business_id": business_id, "id": branch_id}).first()
                if active_staff is not None:
                    raise RepositoryConflictError("Active staff are assigned to the branch.")
                open_transfer = con.execute(text("""SELECT t.id FROM stock_transfers t
                    WHERE t.business_id=:business_id AND (t.source_branch_id=:id OR t.destination_branch_id=:id)
                      AND (t.status IN ('PENDING','IN_TRANSIT') OR EXISTS
                        (SELECT 1 FROM stock_transfer_items i WHERE i.business_id=t.business_id AND i.transfer_id=t.id AND i.in_transit_qty>0)) LIMIT 1"""),
                    {"business_id":business_id,"id":branch_id}).first()
                if open_transfer is not None:raise RepositoryConflictError("Resolve outstanding transfers before deactivation.")
                con.execute(text("""
                    UPDATE branches SET is_active = 0
                    WHERE business_id = :business_id AND id = :id
                """), {"business_id": business_id, "id": branch_id})
                row = con.execute(text(_SELECT + " AND id = :id"), {
                    "business_id": business_id, "id": branch_id,
                }).mappings().one()
            return _record(row)
        except SQLAlchemyError as exc:
            raise RepositoryPersistenceError("Could not deactivate branch.") from exc


def install_local_mysql_branches(app):
    """Opt into real branch persistence only for local test DB."""
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if (url.drivername != "mysql+mysqlconnector" or url.database != "branchwise"
            or app.config.get("APP_ENV") != "development"):
        raise ValueError("Branch adapter is restricted to local branchwise development.")
    install_branch_repository(app, MySQLBranchRepository())
    return app
