"""Authenticated MySQL supplier, purchase-order and receipt routes.

Persistence layer for the BranchWise MySQL schema. No schema creation.
All read/write queries derive tenant/branch/actor from the verified session.
Receiving is transactional, quantity-checked, idempotent and ledger-backed.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.config.database import db
from src.core.permissions import Role, SUPPLIERS_VIEW, SUPPLIERS_MANAGE, PURCHASES_MANAGE, PURCHASES_MANAGE_AUTHORIZED
from src.core.request_validation import read_json_object
from src.core.request_validation import field_length_errors
from src.core.response_helpers import error_response, json_response
from src.core.session_auth import require_authenticated_session
from src.modules.suppliers.supplier_validation import OPTIONAL_FIELDS, validate_supplier_input

commerce_bp = Blueprint("mysql_commerce", __name__, url_prefix="/api")
_S_FIELDS = {"name", *OPTIONAL_FIELDS}
_S_LIMITS = {"name":160,"contact_person":160,"phone":30,"email":254,"address":255,"notes":65535}
_MONEY = Decimal("0.001")
_MAX_UNIT = Decimal("99999999999.999")
_MAX_SUM = Decimal("9999999999999.999")


class _BusinessConflict(Exception):
    """Rollback the complete receipt transaction for domain conflicts."""


def _err(exc):
    if isinstance(exc, IntegrityError) and ("duplicate entry" in str(exc.orig).lower()
            or "unique constraint failed" in str(exc.orig).lower()):
        return error_response("A duplicate value conflicts with an existing record.",status_code=409)
    return error_response("The database operation could not be completed.",status_code=500)


def _not_found():
    return error_response("Resource not found.",status_code=404)


def _conflict(reason="The request conflicts with the current resource state."):
    return error_response(reason,status_code=409)


def _bad(field,message):
    return error_response(errors={field:message},status_code=400)


def _principal(con, actor, permission, *, branch_id=None, write=False):
    p=actor.principal
    if (permission not in p.permissions or type(p.business_id) is not int
            or type(actor.user_id) is not int):
        return None
    q="""SELECT role,branch_id,is_active,access_version FROM users
           WHERE business_id=:bid AND id=:uid"""
    if write:q+=" FOR UPDATE"
    row=con.execute(text(q),{"bid":p.business_id,"uid":actor.user_id}).mappings().first()
    roles={"OWNER":Role.OWNER,"BRANCH_MANAGER":Role.BRANCH_MANAGER,"EMPLOYEE":Role.EMPLOYEE}
    if (row is None or not row["is_active"] or roles.get(row["role"]) is not p.role
            or row["branch_id"] != p.branch_id
            or row["access_version"] != actor.access_version_at_login):
        return None
    if branch_id is not None and p.role is not Role.OWNER and p.branch_id != branch_id:
        return None
    return p.business_id


def _supplier_row(r):
    return {key:(bool(r[key]) if key == "is_active" else r[key])
            for key in ("id","business_id","name","contact_person","phone","email","address","notes","is_active")}


def _supplier(con,bid,sid,*,lock=False):
    sql="""SELECT id,business_id,name,contact_person,phone,email,address,notes,is_active
           FROM suppliers WHERE business_id=:bid AND id=:sid"""
    return con.execute(text(sql+(" FOR UPDATE" if lock else "")),
                       {"bid":bid,"sid":sid}).mappings().first()


def _supplier_validate(data, *, partial=False):
    if not isinstance(data,dict):return {"body":"Must be a JSON object."}
    errors={}
    if set(data)-_S_FIELDS:errors["fields"]="Unknown supplier fields."
    if partial:
        if not data:errors["body"]="At least one field is required."
        if "name" in data:errors.update(validate_supplier_input({"name":data["name"]}))
        fields={k:v for k,v in data.items() if k!="name"}
        if fields:errors.update({k:v for k,v in validate_supplier_input({"name":"x",**fields}).items() if k!="name"})
    else:errors.update(validate_supplier_input(data))
    for k,v in data.items():
        if k not in _S_FIELDS:continue
        if isinstance(v,str) and len(v.strip())>_S_LIMITS[k]:errors[k]=f"Maximum {_S_LIMITS[k]} characters."
    errors.update(field_length_errors(data, {}, byte_limits={"notes": 65535}))
    return errors


@commerce_bp.get("/suppliers")
@require_authenticated_session
def suppliers_list():
    actor=g.authenticated_session
    try:
        with db.engine.connect() as con:
            bid=_principal(con,actor,SUPPLIERS_VIEW)
            if bid is None:return error_response("Permission denied.",status_code=403)
            rows=con.execute(text("""SELECT id,business_id,name,contact_person,phone,
                   email,address,notes,is_active FROM suppliers WHERE business_id=:bid
                   ORDER BY id"""),{"bid":bid}).mappings().all()
            return json_response({"data":[_supplier_row(row) for row in rows]})
    except SQLAlchemyError as exc:return _err(exc)


@commerce_bp.post("/suppliers")
@require_authenticated_session
def suppliers_create():
    data,err=read_json_object()
    if err:return error_response(err,status_code=400)
    errors=_supplier_validate(data)
    if errors:return error_response(errors=errors,status_code=400)
    actor=g.authenticated_session
    values={k:(v.strip() or None if isinstance(v,str) else None) for k,v in data.items() if k in _S_FIELDS}
    values.update({"name":data["name"].strip(),"actor":actor.user_id})
    try:
        with db.engine.begin() as con:
            bid=_principal(con,actor,SUPPLIERS_MANAGE,write=True)
            if bid is None:return error_response("Permission denied.",status_code=403)
            values["bid"]=bid
            # Always use parameterized insert; never interpolate user-selected columns.
            result=con.execute(text("""INSERT INTO suppliers(business_id,name,contact_person,
                phone,email,address,notes) VALUES (:bid,:name,:contact_person,:phone,
                :email,:address,:notes)"""),
                {k:values.get(k) for k in ("bid","name","contact_person","phone","email","address","notes")})
            row=_supplier(con,bid,int(result.lastrowid))
        return json_response({"data":_supplier_row(row)},status_code=201)
    except SQLAlchemyError as exc:return _err(exc)


@commerce_bp.get("/suppliers/<int:supplier_id>")
@require_authenticated_session
def suppliers_get(supplier_id):
    actor=g.authenticated_session
    try:
        with db.engine.connect() as con:
            bid=_principal(con,actor,SUPPLIERS_VIEW)
            if bid is None:return error_response("Permission denied.",status_code=403)
            row=_supplier(con,bid,supplier_id)
            return json_response({"data":_supplier_row(row)}) if row else _not_found()
    except SQLAlchemyError as exc:return _err(exc)


@commerce_bp.patch("/suppliers/<int:supplier_id>")
@require_authenticated_session
def suppliers_update(supplier_id):
    data,err=read_json_object()
    if err:return error_response(err,status_code=400)
    errors=_supplier_validate(data,partial=True)
    if errors:return error_response(errors=errors,status_code=400)
    actor=g.authenticated_session
    try:
        with db.engine.begin() as con:
            bid=_principal(con,actor,SUPPLIERS_MANAGE,write=True)
            if bid is None:return error_response("Permission denied.",status_code=403)
            if _supplier(con,bid,supplier_id,lock=True) is None:return _not_found()
            for field in _S_FIELDS:
                if field in data:
                    # Column comes exclusively from a static whitelist.
                    value=data[field].strip() or None if isinstance(data[field],str) else None
                    con.execute(text(f"UPDATE suppliers SET {field}=:value WHERE business_id=:bid AND id=:sid"),
                        {"bid":bid,"sid":supplier_id,"value":value})
            row=_supplier(con,bid,supplier_id)
        return json_response({"data":_supplier_row(row)})
    except SQLAlchemyError as exc:return _err(exc)


@commerce_bp.patch("/suppliers/<int:supplier_id>/status")
@require_authenticated_session
def suppliers_status(supplier_id):
    data,err=read_json_object()
    if err:return error_response(err,status_code=400)
    if set(data)!={"is_active"} or type(data.get("is_active")) is not bool:
        return _bad("is_active","Provide exactly one boolean is_active field.")
    actor=g.authenticated_session
    try:
        with db.engine.begin() as con:
            bid=_principal(con,actor,SUPPLIERS_MANAGE,write=True)
            if bid is None:return error_response("Permission denied.",status_code=403)
            row=_supplier(con,bid,supplier_id,lock=True)
            if row is None:return _not_found()
            con.execute(text("""UPDATE suppliers SET is_active=:active
              WHERE business_id=:bid AND id=:sid"""),
              {"active":data["is_active"],"bid":bid,"sid":supplier_id})
            row=_supplier(con,bid,supplier_id)
        return json_response({"data":_supplier_row(row)})
    except SQLAlchemyError as exc:return _err(exc)


def _money(value):
    if type(value) is bool or isinstance(value,float):raise ValueError("Use decimal text or integer.")
    try:d=Decimal(value)
    except (TypeError,InvalidOperation,ValueError):raise ValueError("Invalid decimal.") from None
    try:
        valid = d.is_finite() and d>=0 and d<=_MAX_UNIT and d.quantize(_MONEY)==d
    except InvalidOperation:
        valid = False
    if not valid:
        raise ValueError("Must fit DECIMAL(14,3) with 3 decimal places.")
    return d


def _order_inputs(data):
    if not isinstance(data,dict) or set(data)!={"supplier_id","branch_id","items"}:
        raise ValueError("Use supplier_id, branch_id and items only.")
    if any(type(data[k]) is not int or data[k]<1 for k in ("supplier_id","branch_id")):
        raise ValueError("Supplier and branch IDs must be positive integers.")
    if not isinstance(data["items"],list) or not data["items"] or len(data["items"])>100:
        raise ValueError("Provide 1–100 purchase lines.")
    rows=[]
    for item in data["items"]:
        if not isinstance(item,dict) or not {"quantity","purchase_cost"}<=set(item) or set(item)-{"product_id","variant_id","quantity","purchase_cost"}:
            raise ValueError("Each line requires quantity, purchase_cost and product/variant ID.")
        pid,vid=item.get("product_id"),item.get("variant_id")
        if (pid is None and vid is None) or any(type(v) is not int or v<1 for v in (pid,vid) if v is not None):
            raise ValueError("Each line requires a valid product or variant ID.")
        q=item["quantity"]
        if type(q) is not int or q<1 or q>1_000_000:
            raise ValueError("Quantity must be between 1 and 1,000,000.")
        cost=_money(item["purchase_cost"])
        rows.append((pid,vid,q,cost))
    return rows


def _order_permission(p):
    return PURCHASES_MANAGE if p.role is Role.OWNER else PURCHASES_MANAGE_AUTHORIZED


def _order_row(con,bid,oid,*,lock=False):
    q="""SELECT id,business_id,branch_id,supplier_id,purchase_reference,
          status,ordered_by_user_id,expected_total_cost,ordered_at
          FROM purchase_orders WHERE business_id=:bid AND id=:oid"""
    return con.execute(text(q+(" FOR UPDATE" if lock else "")),
             {"bid":bid,"oid":oid}).mappings().first()


def _line_row(row):
    return {"id":int(row["id"]),"variant_id":int(row["variant_id"]),
            "ordered_qty":int(row["ordered_qty"]),"received_qty":int(row["received_qty"]),
            "unit_cost":format(row["unit_cost"],".3f"),"line_total":format(row["line_total"],".3f")}


def _order_detail(con,bid,oid,*,lock=False):
    row=_order_row(con,bid,oid,lock=lock)
    if row is None:return None
    lines=con.execute(text("""SELECT i.id,i.variant_id,i.ordered_qty,i.unit_cost,i.line_total,
         COALESCE((SELECT SUM(ri.received_qty) FROM purchase_receipt_items ri
             JOIN purchase_receipts r ON ri.business_id=r.business_id
                 AND ri.purchase_receipt_id=r.id
             WHERE ri.business_id=i.business_id AND ri.purchase_order_item_id=i.id
                 AND r.purchase_order_id=i.purchase_order_id),0) AS received_qty
         FROM purchase_order_items i WHERE i.business_id=:bid
              AND i.purchase_order_id=:oid ORDER BY i.id"""),
         {"bid":bid,"oid":oid}).mappings().all()
    return {"id":int(row["id"]),"business_id":int(row["business_id"]),
       "branch_id":int(row["branch_id"]),"supplier_id":int(row["supplier_id"]),
       "purchase_reference":row["purchase_reference"],"status":row["status"],
       "expected_total_cost":format(row["expected_total_cost"],".3f"),
       "items":[_line_row(x) for x in lines]}


@commerce_bp.get("/purchase-orders")
@require_authenticated_session
def purchases_list():
    actor=g.authenticated_session
    try:
        with db.engine.connect() as con:
            bid=_principal(con,actor,_order_permission(actor.principal))
            if bid is None:return error_response("Permission denied.",status_code=403)
            rows=con.execute(text("""SELECT id,branch_id,purchase_reference,status,expected_total_cost
               FROM purchase_orders WHERE business_id=:bid""" +
               ("" if actor.principal.role is Role.OWNER else " AND branch_id=:branch")+
               " ORDER BY id DESC"),{"bid":bid,"branch":actor.principal.branch_id}).mappings().all()
            return json_response({"data":[{"id":int(r["id"]),"branch_id":r["branch_id"],
                "purchase_reference":r["purchase_reference"],"status":r["status"],
                "expected_total_cost":format(r["expected_total_cost"],".3f")} for r in rows]})
    except SQLAlchemyError as exc:return _err(exc)


@commerce_bp.get("/purchase-orders/<int:order_id>")
@require_authenticated_session
def purchases_get(order_id):
    actor=g.authenticated_session
    try:
        with db.engine.connect() as con:
            bid=_principal(con,actor,_order_permission(actor.principal))
            if bid is None:return error_response("Permission denied.",status_code=403)
            row=_order_detail(con,bid,order_id)
            if row is None or (actor.principal.role is not Role.OWNER and row["branch_id"]!=actor.principal.branch_id):
                return _not_found()
            return json_response({"data":row})
    except SQLAlchemyError as exc:return _err(exc)


@commerce_bp.post("/purchase-orders")
@require_authenticated_session
def purchases_create():
    data,err=read_json_object()
    if err:return error_response(err,status_code=400)
    try:lines=_order_inputs(data)
    except ValueError as exc:return _bad("body",str(exc))
    actor=g.authenticated_session
    try:
        with db.engine.begin() as con:
            bid=_principal(con,actor,_order_permission(actor.principal),branch_id=data["branch_id"],write=True)
            if bid is None:return error_response("Permission denied.",status_code=403)
            branch=con.execute(text("""SELECT id FROM branches WHERE business_id=:bid
                       AND id=:branch AND is_active=1 FOR UPDATE"""),
                       {"bid":bid,"branch":data["branch_id"]}).first()
            supplier=con.execute(text("""SELECT id FROM suppliers WHERE business_id=:bid
                       AND id=:sid AND is_active=1"""),
                       {"bid":bid,"sid":data["supplier_id"]}).first()
            if branch is None or supplier is None:return _not_found()
            accepted=[];seen=set();total=Decimal("0.000")
            for pid,vid,quantity,cost in lines:
                if vid is None:
                    variant=con.execute(text("""SELECT v.id,v.product_id FROM product_variants v
                         JOIN products p ON p.id=v.product_id AND p.business_id=v.business_id
                         WHERE v.business_id=:bid AND v.product_id=:pid AND v.is_default=1
                           AND v.is_active=1 AND p.is_active=1"""),
                           {"bid":bid,"pid":pid}).mappings().first()
                else:
                    variant=con.execute(text("""SELECT v.id,v.product_id FROM product_variants v
                         JOIN products p ON p.id=v.product_id AND p.business_id=v.business_id
                         WHERE v.business_id=:bid AND v.id=:vid AND v.is_active=1 AND p.is_active=1"""),
                         {"bid":bid,"vid":vid}).mappings().first()
                if variant is None or (pid is not None and int(variant["product_id"])!=pid):return _not_found()
                vid=int(variant["id"])
                if vid in seen:return _bad("items","A variant cannot occur twice in one purchase.")
                seen.add(vid)
                amount=cost*quantity
                total+=amount
                if total>_MAX_SUM:return _bad("items","Total exceeds supported precision.")
                accepted.append((vid,quantity,cost,amount))
            ref="PO-"+uuid.uuid4().hex[:28]
            inserted=con.execute(text("""INSERT INTO purchase_orders
                 (business_id,branch_id,supplier_id,purchase_reference,ordered_by_user_id,expected_total_cost)
                 VALUES(:bid,:branch,:sid,:ref,:uid,:total)"""),
                 {"bid":bid,"branch":data["branch_id"],"sid":data["supplier_id"],
                  "ref":ref,"uid":actor.user_id,"total":str(total)})
            oid=int(inserted.lastrowid)
            for vid,q,cost,amount in accepted:
                con.execute(text("""INSERT INTO purchase_order_items
                     (business_id,purchase_order_id,variant_id,ordered_qty,unit_cost,line_total)
                     VALUES(:bid,:oid,:vid,:q,:cost,:total)"""),
                     {"bid":bid,"oid":oid,"vid":vid,"q":q,"cost":str(cost),"total":str(amount)})
            response=_order_detail(con,bid,oid)
        return json_response({"data":response},status_code=201)
    except SQLAlchemyError as exc:return _err(exc)


def _receiving_inputs(data):
    if (not isinstance(data,dict) or set(data)!={"request_key","items"}
            or not isinstance(data.get("request_key"),str)
            or not 1<=len(data["request_key"].strip())<=120
            or not isinstance(data.get("items"),list) or not data["items"]
            or len(data["items"])>100):
        raise ValueError("Provide request_key and 1–100 receipt items.")
    quantities={}
    for item in data["items"]:
        if not isinstance(item,dict) or set(item)!={"purchase_order_line_id","received_quantity"}:
            raise ValueError("Each receipt item requires purchase_order_line_id and received_quantity.")
        lid=item["purchase_order_line_id"];qty=item["received_quantity"]
        if type(lid) is not int or lid<=0 or type(qty) is not int or qty<=0:
            raise ValueError("Line IDs and received quantities must be positive integers.")
        if lid in quantities:raise ValueError("Receipt lines must not repeat.")
        quantities[lid]=qty
    return data["request_key"].strip(),quantities


def _receipt_response(con,bid,rid):
    header=con.execute(text("""SELECT id,purchase_order_id,receipt_reference,request_key
           FROM purchase_receipts WHERE business_id=:bid AND id=:rid"""),
           {"bid":bid,"rid":rid}).mappings().first()
    lines=con.execute(text("""SELECT purchase_order_item_id,received_qty
           FROM purchase_receipt_items WHERE business_id=:bid AND purchase_receipt_id=:rid
           ORDER BY purchase_order_item_id"""),{"bid":bid,"rid":rid}).mappings().all()
    return {"receipt_id":int(header["id"]),"purchase_order_id":int(header["purchase_order_id"]),
            "receipt_reference":header["receipt_reference"],"request_key":header["request_key"],
            "items":[{"purchase_order_line_id":int(r["purchase_order_item_id"]),
                     "received_quantity":int(r["received_qty"])} for r in lines]}


@commerce_bp.post("/purchase-orders/<int:order_id>/receipts")
@require_authenticated_session
def purchases_receive(order_id):
    data,err=read_json_object()
    if err:return error_response(err,status_code=400)
    try:key,quantities=_receiving_inputs(data)
    except ValueError as exc:return _bad("body",str(exc))
    actor=g.authenticated_session
    canonical=json.dumps({"order_id":order_id,"items":sorted(quantities.items())},separators=(",",":"),sort_keys=True)
    digest=hashlib.sha256(canonical.encode()).hexdigest()
    try:
        with db.engine.begin() as con:
            bid=_principal(con,actor,_order_permission(actor.principal),write=True)
            if bid is None:return error_response("Permission denied.",status_code=403)
            order=_order_row(con,bid,order_id,lock=True)
            if order is None or (actor.principal.role is not Role.OWNER
                        and order["branch_id"]!=actor.principal.branch_id):return _not_found()
            existing=con.execute(text("""SELECT id,payload_sha256,status FROM idempotency_requests
                WHERE business_id=:bid AND operation_scope='PURCHASE_RECEIVE' AND request_key=:key
                FOR UPDATE"""),{"bid":bid,"key":key}).mappings().first()
            if existing is not None:
                if existing["payload_sha256"]!=digest:return _conflict("Request key reused with different content.")
                receipt=con.execute(text("""SELECT id FROM purchase_receipts WHERE business_id=:bid
                    AND request_key=:key AND purchase_order_id=:oid"""),
                    {"bid":bid,"key":key,"oid":order_id}).scalar_one_or_none()
                if existing["status"]=="COMPLETED" and receipt is not None:
                    return json_response({"data":_receipt_response(con,bid,int(receipt)),"replayed":True})
                return _conflict("Receipt is still in progress or has failed.")
            if order["status"]=="RECEIVED":return _conflict("Order already fully received.")
            # Serializes receipts against the parent purchase order.
            items=con.execute(text("""SELECT id,variant_id,ordered_qty FROM purchase_order_items
                WHERE business_id=:bid AND purchase_order_id=:oid ORDER BY variant_id,id"""),
                {"bid":bid,"oid":order_id}).mappings().all()
            byid={int(i["id"]):i for i in items}
            if any(lid not in byid for lid in quantities):return _not_found()
            con.execute(text("""INSERT INTO idempotency_requests
              (business_id,actor_user_id,operation_scope,request_key,payload_sha256,status)
              VALUES(:bid,:uid,'PURCHASE_RECEIVE',:key,:hash,'IN_PROGRESS')"""),
              {"bid":bid,"uid":actor.user_id,"key":key,"hash":digest})
            for lid,qty in quantities.items():
                received=con.execute(text("""SELECT COALESCE(SUM(ri.received_qty),0)
                   FROM purchase_receipt_items ri JOIN purchase_receipts r
                       ON ri.purchase_receipt_id=r.id AND ri.business_id=r.business_id
                   WHERE ri.business_id=:bid AND ri.purchase_order_item_id=:lid
                      AND r.purchase_order_id=:oid"""),
                    {"bid":bid,"lid":lid,"oid":order_id}).scalar_one()
                if qty+int(received)>int(byid[lid]["ordered_qty"]):
                    raise _BusinessConflict("Received quantity exceeds outstanding purchase quantity.")
            ref="PR-"+uuid.uuid4().hex[:28]
            result=con.execute(text("""INSERT INTO purchase_receipts
                   (business_id,purchase_order_id,receipt_reference,request_key,received_by_user_id)
                   VALUES(:bid,:oid,:ref,:key,:uid)"""),
                   {"bid":bid,"oid":order_id,"ref":ref,"key":key,"uid":actor.user_id})
            receipt_id=int(result.lastrowid)
            # Stable stock lock ordering by variant ID.
            for lid in sorted(quantities,key=lambda i:int(byid[i]["variant_id"])):
                qty=quantities[lid];variant_id=int(byid[lid]["variant_id"])
                receipt_item_id=int(con.execute(text("""INSERT INTO purchase_receipt_items
                    (business_id,purchase_receipt_id,purchase_order_item_id,received_qty)
                    VALUES(:bid,:rid,:lid,:qty)"""),
                    {"bid":bid,"rid":receipt_id,"lid":lid,"qty":qty}).lastrowid)
                con.execute(text("""INSERT INTO inventory_balances
                  (business_id,branch_id,variant_id,available_qty) VALUES(:bid,:branch,:vid,0)
                  ON DUPLICATE KEY UPDATE id=id"""),
                  {"bid":bid,"branch":order["branch_id"],"vid":variant_id})
                bal=con.execute(text("""SELECT id,available_qty FROM inventory_balances
                  WHERE business_id=:bid AND branch_id=:branch AND variant_id=:vid FOR UPDATE"""),
                  {"bid":bid,"branch":order["branch_id"],"vid":variant_id}).mappings().one()
                before=int(bal["available_qty"])
                if before+qty>4294967295:raise _BusinessConflict("Stock would overflow the supported quantity range.")
                con.execute(text("""UPDATE inventory_balances SET available_qty=:new
                   WHERE id=:balance_id AND business_id=:bid"""),
                   {"new":before+qty,"balance_id":bal["id"],"bid":bid})
                con.execute(text("""INSERT INTO inventory_movements
                  (business_id,branch_id,variant_id,movement_type,stock_bucket,delta_qty,
                   quantity_before,quantity_after,operation_key,source_type,source_reference,
                   actor_user_id,purchase_receipt_item_id)
                  VALUES (:bid,:branch,:vid,'PURCHASE_RECEIPT','AVAILABLE',:delta,
                    :before,:after,:effect,'PURCHASE_RECEIPT',:ref,:uid,:riid)"""),
                  {"bid":bid,"branch":order["branch_id"],"vid":variant_id,
                   "delta":qty,"before":before,"after":before+qty,
                   "effect":f"purchase-receipt:{receipt_id}:item:{lid}",
                   "ref":ref,"uid":actor.user_id,"riid":receipt_item_id})
            fully_received=True
            for item in items:
                count=int(con.execute(text("""SELECT COALESCE(SUM(ri.received_qty),0)
                  FROM purchase_receipt_items ri JOIN purchase_receipts r
                  ON ri.business_id=r.business_id AND ri.purchase_receipt_id=r.id
                  WHERE ri.business_id=:bid AND ri.purchase_order_item_id=:lid
                       AND r.purchase_order_id=:oid"""),
                    {"bid":bid,"oid":order_id,"lid":item["id"]}).scalar_one())
                if count<int(item["ordered_qty"]):fully_received=False
            con.execute(text("""UPDATE purchase_orders SET status=:status
               WHERE business_id=:bid AND id=:oid"""),
               {"bid":bid,"oid":order_id,"status":"RECEIVED" if fully_received else "PARTIALLY_RECEIVED"})
            response=_receipt_response(con,bid,receipt_id)
            con.execute(text("""UPDATE idempotency_requests
              SET status='COMPLETED',response_http_status=201,response_json=:response,
                  completed_at=UTC_TIMESTAMP(6)
              WHERE business_id=:bid AND operation_scope='PURCHASE_RECEIVE' AND request_key=:key"""),
              {"bid":bid,"key":key,"response":json.dumps({"data":response})})
        return json_response({"data":response},status_code=201)
    except _BusinessConflict as exc:return _conflict(str(exc))
    except SQLAlchemyError as exc:return _err(exc)
