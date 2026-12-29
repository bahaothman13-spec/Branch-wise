"""MySQL inventory, sales, returns, cancellation and catalog approval persistence.

Uses the existing operations routes and validation contracts. Local test DB only.
Unimplemented operations explicitly return 501 instead of pretending to succeed.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import json
import uuid
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from src.config.database import db
from src.core.permissions import (Role, ResourceScope, PRODUCTS_VIEW, INVENTORY_ADJUST,
    SALES_RECORD, SALES_VIEW, SALES_VIEW_AUTHORIZED, SALE_CANCELLATION_REQUEST,
    SALE_CANCELLATION_APPROVAL, RETURNS_RECORD, RETURNS_INSPECT, PRODUCT_REQUEST_SUBMIT,
    PRODUCT_REQUEST_REVIEW, PRODUCT_REQUEST_COMMENT, PRODUCT_CATALOG_APPROVAL)
from src.repositories.contracts import (RepositoryAuthorizationError, RepositoryConflictError,
    RepositoryNotFoundError, RepositoryPersistenceError, RepositoryUnavailableError,
    install_operations_repository)
from src.api.mysql.mysql_commerce_routes import _principal
from src.repositories.mysql.mysql_catalog_adapter import _record_category, _record_product, _record_variant, MySQLCatalogRepository
from src.rules.product_request_rules import (ProductRequest, ProductRequestStatus, ProductChangeType, validate_request_submission as validate_catalog_submission, validate_request_comment as validate_catalog_comment, validate_request_approval as validate_catalog_approval, validate_request_rejection as validate_catalog_rejection)
from src.rules.product_rules import CatalogCodeEntry, ProductCategoryContext, validate_product_creation, validate_product_modification
from src.rules.variant_rules import validate_variant_creation, validate_variant_modification
from src.rules.sale_rules import SaleProductContext, SaleVariantContext, prepare_sale
from src.rules.sales_history_rules import SaleHistoryLine, SaleHistoryRecord
from src.rules.sale_cancellation_rules import (Sale, SaleStatus, SaleCancellationRequest,
    SaleCancellationStatus, validate_request_submission, validate_request_approval,
    validate_request_rejection, calculate_restoration_quantities)
from src.rules.return_rules import ReturnRequest, ReturnStatus, validate_return_submission, validate_unlinked_return_verification
from src.rules.return_inspection_rules import ReturnInspection, ReturnInspectionItem, InspectionCondition, calculate_inspection_inventory_changes
from src.rules.inventory_movement_rules import (ProposedInventoryMovement, MovementType,
    MovementSource, MovementOrigin)
from src.rules.product_overview_rules import (BranchOverviewContext, ProductOverviewVariantRecord,
    BranchInventoryRecord, InventoryMovementHistoryRecord)
from src.rules.variant_rules import ProductContext, ProductVariantContext
from sqlalchemy.engine import make_url


def _rows(con, sql, **params):
    return con.execute(text(sql), params).mappings().all()


def _one(con, sql, **params):
    row=con.execute(text(sql), params).mappings().first()
    if row is None: raise RepositoryNotFoundError('Resource not found.')
    return row


def _exec(con, sql, **params):
    return con.execute(text(sql), params)


@contextmanager
def _connection(actor, permission, *, write=False, branch=None):
    try:
        with (db.engine.begin() if write else db.engine.connect()) as con:
            bid=_principal(con,actor,permission,branch_id=branch,write=write)
            if bid is None: raise RepositoryAuthorizationError('Access denied.')
            yield con,bid
    except IntegrityError as exc:
        raise RepositoryConflictError('Database constraint conflict.') from exc
    except SQLAlchemyError as exc:
        raise RepositoryPersistenceError('Database operation failed.') from exc


def _scope(con, actor, bid, branch, *, active=False, lock=False):
    if actor.principal.role is not Role.OWNER and actor.principal.branch_id!=branch:
        raise RepositoryAuthorizationError('Branch access denied.')
    row=_one(con,'SELECT id,is_active FROM branches WHERE business_id=:bid AND id=:branch'+(' FOR UPDATE' if lock else ''),bid=bid,branch=branch)
    if active and not row['is_active']: raise RepositoryConflictError('Inactive branch.')
    return ResourceScope(bid,branch)


def _variant(con,bid,vid,*,lock=False):
    return _one(con,'''SELECT v.*,p.name AS product_name,p.is_active AS product_active,
      p.selling_price,p.cost_price,p.minimum_stock FROM product_variants v JOIN products p
      ON p.id=v.product_id AND p.business_id=v.business_id WHERE v.business_id=:bid AND v.id=:vid'''
      +(' FOR UPDATE' if lock else ''),bid=bid,vid=vid)


def _balance(con,bid,branch,vid,*,lock=False):
    if lock:
        _exec(con,'''INSERT INTO inventory_balances(business_id,branch_id,variant_id,available_qty)
        VALUES(:bid,:branch,:vid,0) ON DUPLICATE KEY UPDATE id=id''',bid=bid,branch=branch,vid=vid)
    r=_exec(con,'''SELECT id,available_qty,inspection_qty,damaged_qty FROM inventory_balances
      WHERE business_id=:bid AND branch_id=:branch AND variant_id=:vid'''+(' FOR UPDATE' if lock else ''),bid=bid,branch=branch,vid=vid).mappings().first()
    return None if r is None else dict(r,branch_id=branch,product_variant_id=vid)


def _guard_replay_scope(actor,result):
    if actor.principal.role is not Role.OWNER and result.get('data',{}).get('branch_id')!=actor.principal.branch_id:
        raise RepositoryAuthorizationError('Replay outside authorized branch.')


def _claim(con,actor,idem):
    if idem.business_id!=actor.principal.business_id or len(idem.request_key)>120:
        raise ValueError('Invalid idempotency key.')
    p=dict(bid=idem.business_id,uid=actor.user_id,scope=idem.operation_type.value,key=idem.request_key,digest=idem.payload_hash)
    row=_exec(con,'''SELECT actor_user_id,payload_sha256,status,response_json FROM idempotency_requests
      WHERE business_id=:bid AND operation_scope=:scope AND request_key=:key FOR UPDATE''',**p).mappings().first()
    if row:
        if row['actor_user_id']!=actor.user_id or row['payload_sha256']!=idem.payload_hash or row['status']!='COMPLETED':
            raise RepositoryConflictError('Idempotency conflict.')
        result=row['response_json'];result=json.loads(result) if isinstance(result,str) else result
        _guard_replay_scope(actor,result)
        return p,result
    _exec(con,'''INSERT INTO idempotency_requests(business_id,actor_user_id,operation_scope,request_key,payload_sha256,status)
      VALUES(:bid,:uid,:scope,:key,:digest,'IN_PROGRESS')''',**p)
    return p,None


def _complete(con,p,result,status=201):
    _exec(con,'''UPDATE idempotency_requests SET status='COMPLETED',response_http_status=:status,
      response_json=:response,completed_at=UTC_TIMESTAMP(6) WHERE business_id=:bid AND operation_scope=:scope AND request_key=:key''',
      **p,status=status,response=json.dumps(result,ensure_ascii=False))
    return result


def _effect(con,actor,bid,branch,vid,delta,kind,ref,effect,*,bucket='AVAILABLE',reason=None,sale_item=None,cancel=None,return_item=None,transfer_item=None):
    columns={'AVAILABLE':'available_qty','INSPECTION':'inspection_qty','DAMAGED':'damaged_qty'}
    col=columns[bucket]
    b=_balance(con,bid,branch,vid,lock=True);before=int(b[col]);after=before+delta
    if not -2147483648<=delta<=2147483647 or delta==0 or not 0<=after<=4294967295:
        raise RepositoryConflictError('Stock quantity outside supported range.')
    _exec(con,f'UPDATE inventory_balances SET {col}=:after WHERE business_id=:bid AND id=:id',after=after,bid=bid,id=b['id'])
    source={'SALE':'SALE','SALE_CANCELLATION':'SALE_CANCELLATION','MANUAL_ADJUSTMENT':'MANUAL_ADJUSTMENT','RETURN_RESTOCK':'RETURN_INSPECTION','RETURN_SUBMISSION':'RETURN_SUBMISSION','RETURN_INSPECTION':'RETURN_INSPECTION','TRANSFER_DISPATCH':'TRANSFER','TRANSFER_RECEIPT':'TRANSFER','TRANSFER_CANCELLATION':'TRANSFER','TRANSFER_RECONCILIATION':'TRANSFER'}[kind]
    _exec(con,'''INSERT INTO inventory_movements(business_id,branch_id,variant_id,movement_type,stock_bucket,delta_qty,
      quantity_before,quantity_after,operation_key,source_type,source_reference,actor_user_id,reason,sale_item_id,cancellation_request_id,return_item_id,transfer_item_id)
      VALUES(:bid,:branch,:vid,:kind,:bucket,:delta,:before,:after,:effect,:source,:ref,:uid,:reason,:sale_item,:cancel,:return_item,:transfer_item)''',
      bid=bid,branch=branch,vid=vid,kind=kind,bucket=bucket,delta=delta,before=before,after=after,effect=effect,source=source,ref=str(ref),uid=actor.user_id,reason=reason,sale_item=sale_item,cancel=cancel,return_item=return_item,transfer_item=transfer_item)
    return after


def _utc(value):
    if isinstance(value,str):value=datetime.fromisoformat(value)
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _sale_inputs(con,actor,bid,branch,items,*,lock=False):
    scope=_scope(con,actor,bid,branch,active=True,lock=lock)
    products={};variants={};balances={};raw={}
    if not isinstance(items,(list,tuple)) or not items or len(items)>100:raise ValueError('Provide 1–100 sale items.')
    for item in items:
        if not isinstance(item,dict) or type(item.get('product_variant_id')) is not int or item['product_variant_id']<1:raise ValueError('Invalid variant ID.')
    for vid in sorted({i['product_variant_id'] for i in items}):
        v=_variant(con,bid,vid,lock=lock);pid=v['product_id'];raw[vid]=v
        products[pid]=SaleProductContext(pid,ResourceScope(bid,None),Decimal(str(v['selling_price'])),bool(v['product_active']))
        variants[vid]=SaleVariantContext(vid,pid,ResourceScope(bid,None),None if v['override_selling_price'] is None else Decimal(str(v['override_selling_price'])),bool(v['is_active']))
        balances[(branch,vid)]=_balance(con,bid,branch,vid,lock=lock)
    return dict(branch_scope=scope,business_branch_count=1,products=products,variants=variants,inventory_records=balances),raw


def _sale_model(con,actor,bid,sid,*,lock=False):
    r=_one(con,'SELECT * FROM sales WHERE business_id=:bid AND id=:sid'+(' FOR UPDATE' if lock else ''),bid=bid,sid=sid)
    _scope(con,actor,bid,r['branch_id'])
    items=_rows(con,'SELECT variant_id AS product_variant_id,quantity FROM sale_items WHERE business_id=:bid AND sale_id=:sid ORDER BY variant_id',bid=bid,sid=sid)
    return Sale(sid,bid,r['branch_id'],SaleStatus[r['status']],tuple(dict(x) for x in items))


def _return_models(con,bid,sid):
    result=[]
    for r in _rows(con,'SELECT * FROM sales_returns WHERE business_id=:bid AND sale_id=:sid',bid=bid,sid=sid):
        lines=_rows(con,'SELECT variant_id AS product_variant_id,quantity,inspection_qty,resalable_qty,damaged_qty FROM sale_return_items WHERE business_id=:bid AND return_id=:rid',bid=bid,rid=r['id'])
        status=ReturnStatus.PROCESSED if all(not i['inspection_qty'] for i in lines) else ReturnStatus.PARTIALLY_INSPECTED if any(i['resalable_qty'] or i['damaged_qty'] for i in lines) else ReturnStatus.PENDING
        result.append(ReturnRequest(bid,r['branch_id'],r['return_reason'],tuple(dict(i) for i in lines),sid,status))
    return tuple(result)


def _cancellation(r):
    return SaleCancellationRequest(r['sale_id'],r['business_id'],r['branch_id'],r['request_reason'],SaleCancellationStatus[r['status']])


def _cancels(con,bid,**filters):
    sql='''SELECT c.*,s.branch_id FROM sale_cancellation_requests c JOIN sales s ON s.business_id=c.business_id AND s.id=c.sale_id WHERE c.business_id=:bid'''
    for key,col in (('sid','c.sale_id'),('rid','c.id'),('branch','s.branch_id'),('status','c.status')):
        if filters.get(key) is not None:sql+=f' AND {col}=:{key}'
    return _rows(con,sql+' ORDER BY c.id',bid=bid,**filters)


def _cancel_data(r):
    return dict(request_id=r['id'],sale_id=r['sale_id'],branch_id=r['branch_id'],reason=r['request_reason'],status=SaleCancellationStatus[r['status']].value,rejection_reason=r['rejection_reason'],request=_cancellation(r))


def _return_info(con,actor,bid,rid,*,lock=False):
    row=_one(con,'SELECT * FROM sales_returns WHERE business_id=:bid AND id=:rid'+(' FOR UPDATE' if lock else ''),bid=bid,rid=rid)
    _scope(con,actor,bid,row['branch_id'])
    lines=_rows(con,'SELECT * FROM sale_return_items WHERE business_id=:bid AND return_id=:rid ORDER BY variant_id'+(' FOR UPDATE' if lock else ''),bid=bid,rid=rid)
    status=ReturnStatus.PENDING
    if all(not i['inspection_qty'] for i in lines):status=ReturnStatus.PROCESSED
    elif any(i['resalable_qty'] or i['damaged_qty'] for i in lines):status=ReturnStatus.PARTIALLY_INSPECTED
    elif row['sale_id'] is None and _exec(con,"SELECT COUNT(*) FROM audit_logs WHERE business_id=:bid AND event_key=:key AND action='VERIFY_RETURN'",bid=bid,key=f'return-verify:{rid}').scalar_one():status=ReturnStatus.VERIFIED
    items=tuple(dict(product_variant_id=i['variant_id'],quantity=i['quantity']) for i in lines)
    model=ReturnRequest(bid,row['branch_id'],row['return_reason'],items,row['sale_id'],status)
    data=dict(return_id=rid,return_reference=row['return_reference'],branch_id=row['branch_id'],original_sale_id=row['sale_id'],reason=row['return_reason'],status=status.value,items=[dict(return_item_id=i['id'],product_variant_id=i['variant_id'],quantity=i['quantity'],inspection_qty=i['inspection_qty'],resalable_qty=i['resalable_qty'],damaged_qty=i['damaged_qty']) for i in lines])
    # Condensed trusted totals for pre-validation; actual individual inspections are audited.
    final=[]
    for i in lines:
        for col,condition in [('resalable_qty',InspectionCondition.RESALABLE),('damaged_qty',InspectionCondition.DAMAGED)]:
            if i[col]:final.append(ReturnInspectionItem(i['id'],i[col],condition))
    history=(ReturnInspection(1,tuple(final)),) if final else ()
    return model,lines,data,history


_CHANGE_TO_DB={ProductChangeType.ADD_PRODUCT:'CREATE_PRODUCT',ProductChangeType.MODIFY_PRODUCT:'UPDATE_PRODUCT',ProductChangeType.ADD_VARIANT:'CREATE_VARIANT',ProductChangeType.MODIFY_VARIANT:'UPDATE_VARIANT'}
_DB_TO_CHANGE={v:k for k,v in _CHANGE_TO_DB.items()}

def _json_value(value,default):
    return default if value is None else json.loads(value) if isinstance(value,str) else value

def _catalog_request_permission(actor):
    return PRODUCT_CATALOG_APPROVAL if actor.principal.role is Role.OWNER else PRODUCT_REQUEST_REVIEW if actor.principal.role is Role.BRANCH_MANAGER else PRODUCT_REQUEST_SUBMIT

def _catalog_request_row(con,actor,bid,rid,*,lock=False):
    r=_one(con,'SELECT * FROM catalog_change_requests WHERE business_id=:bid AND id=:rid'+(' FOR UPDATE' if lock else ''),bid=bid,rid=rid)
    _scope(con,actor,bid,r['branch_id'])
    return r

def _catalog_request_model(r):
    return ProductRequest(r['business_id'],r['branch_id'],_DB_TO_CHANGE[r['request_type']],True,ProductRequestStatus[r['status']])

def _catalog_request_data(r):
    snapshot=_json_value(r['proposed_values_json'],{})
    return dict(request_id=r['id'],branch_id=r['branch_id'],requester_user_id=r['requester_user_id'],change_type=_DB_TO_CHANGE[r['request_type']].value,status=ProductRequestStatus[r['status']].value,reason=snapshot.get('reason'),payload=snapshot.get('payload'),manager_comment=r['manager_comment'],rejection_reason=r['rejection_reason'])

def _catalog_request_payload(con,actor,bid,kind,raw,*,approval):
    """Validate a proposed snapshot using the same rules as direct catalog writes.
    The public contract uses product_code for product and sku/code for variants;
    modify requests supply product_id (+ variant_id for variants) plus changes.
    """
    if not isinstance(raw,dict):raise ValueError('Payload must be an object.')
    payload=dict(raw); pid=None;vid=None;principal=actor.principal
    codes=tuple(CatalogCodeEntry(bid,r['code'],r['resource_type'].lower(),r['product_id'] if r['resource_type']=='PRODUCT' else r['variant_id']) for r in _rows(con,'SELECT * FROM catalog_code_registry WHERE business_id=:bid',bid=bid))
    if kind in (ProductChangeType.ADD_PRODUCT,ProductChangeType.MODIFY_PRODUCT):
        if kind is ProductChangeType.MODIFY_PRODUCT:
            pid=payload.pop('product_id',None)
            if type(pid) is not int or pid<1:raise ValueError('product_id is required.')
            current=_record_product(_one(con,'SELECT * FROM products WHERE business_id=:bid AND id=:pid'+(' FOR UPDATE' if approval else ''),bid=bid,pid=pid)).data
            changes=payload.pop('changes',payload)
            if not isinstance(changes,dict) or not changes:raise ValueError('changes must be an object.')
            cid=changes.get('category_id',current.category_id)
            cat=_record_category(_one(con,'SELECT * FROM categories WHERE business_id=:bid AND id=:cid',bid=bid,cid=cid))
            proposal=validate_product_modification(principal,product_id=pid,product_scope=ResourceScope(bid,None),current_data=current,changes=changes,category=ProductCategoryContext(cat.category_id,cat.scope,cat.is_active),catalog_codes=codes,is_request=not approval).data
            normalized={'product_id':pid,'changes':changes}
        else:
            if set(payload)-{'name','product_code','category_id','selling_price','cost_price'} or not {'name','product_code','category_id','selling_price'}<=set(payload):raise ValueError('Provide name, product_code, category_id and selling_price.')
            cat=_record_category(_one(con,'SELECT * FROM categories WHERE business_id=:bid AND id=:cid',bid=bid,cid=payload['category_id']))
            proposal=validate_product_creation(principal,**payload,category=ProductCategoryContext(cat.category_id,cat.scope,cat.is_active),catalog_codes=codes,is_request=not approval).data
            normalized=payload
    else:
        pid=payload.pop('product_id',None)
        if type(pid) is not int or pid<1:raise ValueError('product_id is required.')
        _one(con,'SELECT id FROM products WHERE business_id=:bid AND id=:pid'+(' FOR UPDATE' if approval else ''),bid=bid,pid=pid)
        product=ProductContext(pid,ResourceScope(bid,None));variants=_rows(con,'SELECT * FROM product_variants WHERE business_id=:bid AND product_id=:pid',bid=bid,pid=pid)
        contexts=tuple(ProductVariantContext(v['id'],pid,ResourceScope(bid,None),bool(v['is_default'])) for v in variants)
        if kind is ProductChangeType.ADD_VARIANT:
            if 'sku' in payload and 'code' not in payload:payload['code']=payload.pop('sku')
            if 'code' not in payload or set(payload)-{'code','size','color','selling_price','cost_price','is_default'}:raise ValueError('Invalid variant payload.')
            proposal=validate_variant_creation(principal,product_id=pid,product=product,**payload,catalog_codes=codes,existing_variants=contexts,is_request=not approval).data
            normalized={'product_id':pid,**payload}
        else:
            vid=payload.pop('variant_id',payload.pop('product_variant_id',None))
            if type(vid) is not int or vid<1:raise ValueError('variant_id is required.')
            current=next((v for v in variants if v['id']==vid),None)
            if current is None:raise RepositoryNotFoundError('Variant not found.')
            changes=payload.pop('changes',payload)
            if not isinstance(changes,dict):raise ValueError('changes must be an object.')
            changes=dict(changes)
            if 'sku' in changes and 'code' not in changes:changes['code']=changes.pop('sku')
            proposal=validate_variant_modification(principal,product_id=pid,product=product,product_variant_id=vid,variant=next(v for v in contexts if v.variant_id==vid),current_data=_record_variant(current).data,changes=changes,catalog_codes=codes,existing_variants=contexts,is_request=not approval).data
            normalized={'product_id':pid,'variant_id':vid,'changes':changes}
    return (proposal if approval else normalized),pid,vid


def _unavailable(*args,**kwargs):
    raise RepositoryUnavailableError('Operation persistence is not implemented.')


class MySQLOperationsRepository:

    def replay_committed(self,*,actor,idempotency_request,permission):
        idem=idempotency_request
        if len(idem.request_key)>120:raise ValueError('Idempotency key may contain at most 120 characters.')
        with _connection(actor,permission) as (con,bid):
            row=_exec(con,"""SELECT actor_user_id,payload_sha256,status,response_json FROM idempotency_requests
            WHERE business_id=:bid AND operation_scope=:scope AND request_key=:key""",bid=bid,scope=idem.operation_type.value,key=idem.request_key).mappings().first()
            if row is None:return None
            if row['actor_user_id']!=actor.user_id or row['payload_sha256']!=idem.payload_hash or row['status']!='COMPLETED':raise RepositoryConflictError('Idempotency conflict.')
            result=row['response_json'];result=json.loads(result) if isinstance(result,str) else result
            _guard_replay_scope(actor,result)
            return result

    def get_product_overview_inputs(self,*,actor,product_id,branch_id):
        with _connection(actor,PRODUCTS_VIEW) as (con,bid):
            p=_one(con,'SELECT * FROM products WHERE business_id=:bid AND id=:pid',bid=bid,pid=product_id)
            cat=_one(con,'SELECT * FROM categories WHERE business_id=:bid AND id=:cid',bid=bid,cid=p['category_id'])
            pr=_record_product(p);vs=_rows(con,'SELECT * FROM product_variants WHERE business_id=:bid AND product_id=:pid',bid=bid,pid=product_id)
            q='SELECT id,name FROM branches WHERE business_id=:bid';branch=branch_id if actor.principal.role is Role.OWNER else actor.principal.branch_id
            if branch_id is not None:_scope(con,actor,bid,branch_id)
            if branch is not None:q+=' AND id=:branch'
            bs=_rows(con,q,bid=bid,branch=branch)
            branches=tuple(BranchOverviewContext(b['id'],b['name'],ResourceScope(bid,b['id'])) for b in bs)
            vr=tuple(ProductOverviewVariantRecord(ProductVariantContext(v['id'],product_id,ResourceScope(bid,None),bool(v['is_default'])),_record_variant(v).data) for v in vs)
            inv={};mov=[]
            for b in bs:
                for v in vs:
                    bal=_balance(con,bid,b['id'],v['id'])
                    minstock=v['override_minimum_stock'] if v['override_minimum_stock'] is not None else p['minimum_stock']
                    if bal is None:bal={'available_qty':0,'inspection_qty':0,'damaged_qty':0}
                    transit=_exec(con,'''SELECT COALESCE(SUM(i.in_transit_qty),0) FROM stock_transfer_items i JOIN stock_transfers t ON t.id=i.transfer_id AND t.business_id=i.business_id WHERE t.business_id=:bid AND t.destination_branch_id=:branch AND i.variant_id=:vid''',bid=bid,branch=b['id'],vid=v['id']).scalar_one()
                    inv[(b['id'],v['id'])]=BranchInventoryRecord(b['id'],v['id'],int(bal['available_qty']),int(minstock),int(bal['inspection_qty']),int(bal['damaged_qty']),int(transit),bid)
                    for m in _rows(con,'''SELECT m.*,u.full_name FROM inventory_movements m LEFT JOIN users u ON u.id=m.actor_user_id AND u.business_id=m.business_id WHERE m.business_id=:bid AND m.branch_id=:branch AND m.variant_id=:vid AND m.stock_bucket='AVAILABLE' ORDER BY m.created_at DESC,m.id DESC LIMIT 100''',bid=bid,branch=b['id'],vid=v['id']):
                        if m['movement_type'] not in MovementType._value2member_map_ or m['source_type'] not in MovementSource._value2member_map_:continue
                        mov.append(InventoryMovementHistoryRecord(ProposedInventoryMovement(bid,b['id'],v['id'],MovementType(m['movement_type']),m['delta_qty'],MovementSource(m['source_type']),m['source_reference'],MovementOrigin.ACTOR if m['actor_user_id'] else MovementOrigin.SYSTEM,m['actor_user_id'],m['system_origin'],m['reason']),_utc(m['created_at']),m['full_name']))
            return dict(business_branch_count=len(bs),product=ProductContext(product_id,ResourceScope(bid,None)),product_data=pr.data,category=_record_category(cat),variants=vr,branches=branches,inventory_records=inv,movement_records=tuple(mov))

    def get_inventory_adjustment_inputs(self,*,actor,branch_id,variant_id):
        with _connection(actor,INVENTORY_ADJUST,branch=branch_id) as (con,bid):
            scope=_scope(con,actor,bid,branch_id,active=True)
            v=_variant(con,bid,variant_id)
            if not v['is_active'] or not v['product_active']:raise RepositoryConflictError('Inactive catalog item.')
            return dict(branch_scope=scope,product_scope=ResourceScope(bid,None),variant_scope=ResourceScope(bid,None),business_branch_count=1,inventory_record=_balance(con,bid,branch_id,variant_id))

    def create_manual_adjustment_atomic(self,*,actor,movement,idempotency_request):
        m=movement
        with _connection(actor,INVENTORY_ADJUST,write=True,branch=m.branch_id) as (con,bid):
            _scope(con,actor,bid,m.branch_id,active=True,lock=True);v=_variant(con,bid,m.product_variant_id,lock=True)
            if not v['is_active'] or not v['product_active']:raise RepositoryConflictError('Inactive catalog item.')
            p,replay=_claim(con,actor,idempotency_request)
            if replay is not None:return replay
            if len(m.reason or "")>500:raise ValueError("Reason exceeds 500 characters.")
            after=_effect(con,actor,bid,m.branch_id,m.product_variant_id,m.quantity_delta,'MANUAL_ADJUSTMENT',m.source_reference,m.effect_reference,reason=m.reason)
            return _complete(con,p,{'data':{'branch_id':m.branch_id,'product_variant_id':m.product_variant_id,'available_qty':after,'quantity_delta':m.quantity_delta}})

    def get_sale_creation_inputs(self,*,actor,branch_id,items):
        with _connection(actor,SALES_RECORD,branch=branch_id) as (con,bid):
            return _sale_inputs(con,actor,bid,branch_id,items)[0]

    def create_sale_atomic(self,*,actor,proposal,idempotency_request):
        branch=proposal.branch_id
        with _connection(actor,SALES_RECORD,write=True,branch=branch) as (con,bid):
            _scope(con,actor,bid,branch,active=True,lock=True)
            p,replay=_claim(con,actor,idempotency_request)
            if replay is not None:return replay
            items=[dict(product_id=i.product_id,product_variant_id=i.product_variant_id,quantity=i.quantity) for i in proposal.items]
            ctx,raw=_sale_inputs(con,actor,bid,branch,items,lock=True)
            ctx.pop('business_branch_count');fresh=prepare_sale(actor.principal,actor_id=actor.user_id,items=items,**ctx)
            if fresh!=proposal:raise RepositoryConflictError('Sale context changed; refresh cart.')
            ref='S-'+uuid.uuid4().hex; sid=int(_exec(con,'''INSERT INTO sales(business_id,branch_id,sale_reference,request_key,sold_by_user_id,subtotal,total)
              VALUES(:bid,:branch,:ref,:key,:uid,:total,:total)''',bid=bid,branch=branch,ref=ref,key=p['key'],uid=actor.user_id,total=str(fresh.total_amount)).lastrowid)
            prices={i.product_variant_id:i.unit_price for i in fresh.items};lines=[]
            for d in sorted(fresh.inventory_deductions,key=lambda d:d.product_variant_id):
                vid=d.product_variant_id;v=raw[vid];price=prices[vid];cost=v['override_cost_price'] if v['override_cost_price'] is not None else v['cost_price']
                si=int(_exec(con,'''INSERT INTO sale_items(business_id,sale_id,variant_id,quantity,unit_price,line_total,product_name_snapshot,variant_code_snapshot,unit_cost_at_sale)
                  VALUES(:bid,:sid,:vid,:qty,:price,:total,:name,:code,:cost)''',bid=bid,sid=sid,vid=vid,qty=d.quantity,price=str(price),total=str(price*d.quantity),name=v['product_name'],code=v['variant_code'],cost=str(cost)).lastrowid)
                _effect(con,actor,bid,branch,vid,-d.quantity,'SALE',sid,f'sale:{sid}:{vid}',sale_item=si)
                lines.append(dict(product_id=v['product_id'],product_variant_id=vid,quantity=d.quantity,unit_price=format(price,'.3f'),subtotal=format(price*d.quantity,'.3f')))
            return _complete(con,p,{'data':dict(sale_id=sid,sale_reference=ref,branch_id=branch,status='Completed',total_amount=format(fresh.total_amount,'.3f'),items=lines)})

    def list_sales(self,*,actor):
        permission=SALES_VIEW_AUTHORIZED if actor.principal.role is Role.EMPLOYEE else SALES_VIEW
        with _connection(actor,permission) as (con,bid):
            q='''SELECT s.*,b.name AS branch_name,u.full_name FROM sales s JOIN branches b ON b.id=s.branch_id AND b.business_id=s.business_id JOIN users u ON u.id=s.sold_by_user_id AND u.business_id=s.business_id WHERE s.business_id=:bid'''
            if actor.principal.role is not Role.OWNER:q+=' AND s.branch_id=:branch'
            result=[]
            for s in _rows(con,q,bid=bid,branch=actor.principal.branch_id):
                lines=_rows(con,'''SELECT i.*,v.product_id FROM sale_items i JOIN product_variants v ON v.id=i.variant_id AND v.business_id=i.business_id WHERE i.business_id=:bid AND i.sale_id=:sid ORDER BY i.id''',bid=bid,sid=s['id'])
                result.append(SaleHistoryRecord(s['id'],s['sale_reference'],_utc(s['sold_at']),bid,s['branch_id'],ResourceScope(bid,s['branch_id']),s['branch_name'],s['sold_by_user_id'],s['full_name'],SaleStatus[s['status']],tuple(SaleHistoryLine(i['product_id'],i['product_name_snapshot'],i['variant_id'],i['variant_code_snapshot'],i['quantity'],Decimal(str(i['unit_price'])),Decimal(str(i['line_total']))) for i in lines),Decimal(str(s['total']))))
            return tuple(result)

    def get_sale_cancellation_inputs(self,*,actor,sale_id):
        with _connection(actor,SALE_CANCELLATION_REQUEST) as (con,bid):
            sale=_sale_model(con,actor,bid,sale_id)
            return dict(sale=sale,existing_requests=tuple(_cancellation(r) for r in _cancels(con,bid,sid=sale_id)),existing_returns=_return_models(con,bid,sale_id),business_branch_count=1)

    def request_sale_cancellation_atomic(self,*,actor,request):
        with _connection(actor,SALE_CANCELLATION_REQUEST,write=True,branch=request.branch_id) as (con,bid):
            sale=_sale_model(con,actor,bid,request.sale_id,lock=True)
            validate_request_submission(actor.principal,sale,request.reason,tuple(_cancellation(r) for r in _cancels(con,bid,sid=sale.sale_id)),existing_returns=_return_models(con,bid,sale.sale_id))
            if len(request.reason)>500:raise ValueError('Reason exceeds 500 characters.')
            rid=int(_exec(con,'''INSERT INTO sale_cancellation_requests(business_id,sale_id,requester_user_id,request_reason) VALUES(:bid,:sid,:uid,:reason)''',bid=bid,sid=sale.sale_id,uid=actor.user_id,reason=request.reason).lastrowid)
            return {'data':_cancel_data(_cancels(con,bid,rid=rid)[0])}

    def get_cancellation_decision_inputs(self,*,actor,request_id):
        with _connection(actor,SALE_CANCELLATION_APPROVAL) as (con,bid):
            rows=_cancels(con,bid,rid=request_id)
            if not rows:raise RepositoryNotFoundError('Request not found.')
            r=rows[0];sale=_sale_model(con,actor,bid,r['sale_id'])
            return dict(request=_cancellation(r),sale=sale,existing_returns=_return_models(con,bid,sale.sale_id),business_branch_count=1)

    def list_cancellation_requests(self,*,actor,status):
        permission=SALE_CANCELLATION_REQUEST if actor.principal.role is Role.EMPLOYEE else SALE_CANCELLATION_APPROVAL
        with _connection(actor,permission) as (con,bid):
            return tuple(_cancel_data(r) for r in _cancels(con,bid,branch=actor.principal.branch_id,status=None if status is None else SaleCancellationStatus(status).name))

    def decide_sale_cancellation_atomic(self,*,actor,request_id,request,sale,restoration_quantities,approved,rejection_reason,idempotency_request):
        with _connection(actor,SALE_CANCELLATION_APPROVAL,write=True,branch=sale.branch_id) as (con,bid):
            fresh=_sale_model(con,actor,bid,sale.sale_id,lock=True)
            rows=[r for r in _cancels(con,bid,sid=sale.sale_id,rid=request_id) if r['status']=='PENDING']
            if len(rows)!=1 or _cancellation(rows[0])!=request:raise RepositoryConflictError('Request no longer pending.')
            rid=rows[0]['id']; status='APPROVED' if approved else 'REJECTED';p=None
            if approved:
                p,replay=_claim(con,actor,idempotency_request)
                if replay is not None:return replay
                returns=_return_models(con,bid,fresh.sale_id)
                validate_request_approval(actor.principal,request,fresh,existing_returns=returns)
                restored=calculate_restoration_quantities(fresh,SaleCancellationRequest(fresh.sale_id,bid,fresh.branch_id,request.reason,SaleCancellationStatus.APPROVED),existing_returns=returns)
                for vid,qty in sorted(restored.items()):_effect(con,actor,bid,fresh.branch_id,vid,qty,'SALE_CANCELLATION',rid,f'cancel:{rid}:{vid}',cancel=rid)
                _exec(con,"UPDATE sales SET status='CANCELLED',cancelled_at=UTC_TIMESTAMP(6) WHERE business_id=:bid AND id=:sid",bid=bid,sid=fresh.sale_id)
            else:
                validate_request_rejection(actor.principal,request,fresh,rejection_reason)
                if len(rejection_reason)>500:raise ValueError('Reason exceeds 500 characters.')
            _exec(con,'''UPDATE sale_cancellation_requests SET status=:status,reviewer_user_id=:uid,rejection_reason=:reason,decided_at=UTC_TIMESTAMP(6) WHERE business_id=:bid AND id=:rid''',status=status,uid=actor.user_id,reason=rejection_reason,bid=bid,rid=rid)
            _exec(con,'''INSERT INTO approval_decisions(business_id,sale_cancellation_request_id,actor_user_id,action,comment_text) VALUES(:bid,:rid,:uid,:action,:reason)''',bid=bid,rid=rid,uid=actor.user_id,action='APPROVE' if approved else 'REJECT',reason=rejection_reason)
            data=_cancel_data(_cancels(con,bid,rid=rid)[0]);data.pop('request');result={'data':data}
            return _complete(con,p,result,200) if p else result


    def get_return_submission_inputs(self,*,actor,sale_id,branch_id):
        with _connection(actor,RETURNS_RECORD) as (con,bid):
            sale=None if sale_id is None else _sale_model(con,actor,bid,sale_id)
            branch=sale.branch_id if sale else branch_id
            scope=_scope(con,actor,bid,branch,active=True)
            return dict(sale=sale,branch_scope=scope,business_branch_count=1,existing_returns=_return_models(con,bid,sale_id) if sale else ())

    def submit_return_atomic(self,*,actor,request,idempotency_request):
        branch=request.branch_id
        with _connection(actor,RETURNS_RECORD,write=True,branch=branch) as (con,bid):
            _scope(con,actor,bid,branch,active=True,lock=True)
            p,replay=_claim(con,actor,idempotency_request)
            if replay is not None:return replay
            sale=None if request.original_sale_id is None else _sale_model(con,actor,bid,request.original_sale_id,lock=True)
            fresh=validate_return_submission(actor.principal,request.items,request.reason,sale=sale,branch_id=branch,existing_returns=_return_models(con,bid,sale.sale_id) if sale else ())
            if len(fresh.reason)>500:raise ValueError('Reason exceeds 500 characters.')
            ref='R-'+uuid.uuid4().hex
            rid=int(_exec(con,'''INSERT INTO sales_returns(business_id,branch_id,sale_id,return_reference,request_key,external_source_reference,return_reason,recorded_by_user_id)
            VALUES(:bid,:branch,:sid,:ref,:key,:ext,:reason,:uid)''',bid=bid,branch=branch,sid=fresh.original_sale_id,ref=ref,key=p['key'],ext=None if sale else 'UNLINKED-'+ref,reason=fresh.reason,uid=actor.user_id).lastrowid)
            grouped={}
            for i in fresh.items:grouped[i['product_variant_id']]=grouped.get(i['product_variant_id'],0)+i['quantity']
            for vid,qty in sorted(grouped.items()):
                _variant(con,bid,vid,lock=True)
                si=None if not sale else _one(con,'SELECT id FROM sale_items WHERE business_id=:bid AND sale_id=:sid AND variant_id=:vid',bid=bid,sid=sale.sale_id,vid=vid)['id']
                ri=int(_exec(con,'''INSERT INTO sale_return_items(business_id,return_id,sale_item_id,variant_id,quantity,inspection_qty) VALUES(:bid,:rid,:si,:vid,:qty,:qty)''',bid=bid,rid=rid,si=si,vid=vid,qty=qty).lastrowid)
                _effect(con,actor,bid,branch,vid,qty,'RETURN_SUBMISSION',rid,f'return:{rid}:{vid}:inspection',bucket='INSPECTION',return_item=ri)
            _,_,data,_=_return_info(con,actor,bid,rid)
            return _complete(con,p,{'data':data})

    def list_returns(self,*,actor,status):
        perm=RETURNS_RECORD if actor.principal.role is Role.EMPLOYEE else RETURNS_INSPECT
        with _connection(actor,perm) as (con,bid):
            q='SELECT id FROM sales_returns WHERE business_id=:bid'
            if actor.principal.role is not Role.OWNER:q+=' AND branch_id=:branch'
            out=[]
            for r in _rows(con,q+' ORDER BY id DESC',bid=bid,branch=actor.principal.branch_id):
                model,_,data,_=_return_info(con,actor,bid,r['id'])
                if status is None or model.status.value==status:out.append(dict(data,return_request=model))
            return tuple(out)

    def get_return_inspection_inputs(self,*,actor,return_id):
        with _connection(actor,RETURNS_INSPECT) as (con,bid):
            model,lines,_,history=_return_info(con,actor,bid,return_id)
            return dict(return_request=model,returned_items=tuple(dict(return_item_id=i['id'],product_variant_id=i['variant_id'],quantity=i['quantity']) for i in lines),inspection_id=2,inspection_history=history,business_branch_count=1)

    def verify_unlinked_return_atomic(self,*,actor,return_id,return_request):
        with _connection(actor,RETURNS_INSPECT,write=True,branch=return_request.branch_id) as (con,bid):
            model,_,_,_=_return_info(con,actor,bid,return_id,lock=True)
            validate_unlinked_return_verification(actor.principal,model)
            _exec(con,'''INSERT INTO audit_logs(business_id,actor_user_id,event_key,action,entity_type,entity_id) VALUES(:bid,:uid,:key,'VERIFY_RETURN','RETURN',:rid)''',bid=bid,uid=actor.user_id,key=f'return-verify:{return_id}',rid=return_id)
            _,_,data,_=_return_info(con,actor,bid,return_id)
            return {'data':data}

    def inspect_return_atomic(self,*,actor,return_id,inspection_items,return_request,returned_items,inspection,changes,idempotency_request):
        with _connection(actor,RETURNS_INSPECT,write=True,branch=return_request.branch_id) as (con,bid):
            p,replay=_claim(con,actor,idempotency_request)
            if replay is not None:return replay
            model,lines,_,history=_return_info(con,actor,bid,return_id,lock=True)
            supplied=tuple(dict(return_item_id=i['id'],product_variant_id=i['variant_id'],quantity=i['quantity']) for i in lines)
            fresh=calculate_inspection_inventory_changes(actor.principal,model,supplied,2,inspection_items,inspection_history=history)
            if fresh!=changes:raise RepositoryConflictError('Inspection state changed; refresh return.')
            aid=int(_exec(con,'''INSERT INTO audit_logs(business_id,actor_user_id,event_key,action,entity_type,entity_id,event_data_json) VALUES(:bid,:uid,:key,'INSPECT_RETURN','RETURN',:rid,:data)''',bid=bid,uid=actor.user_id,key='return-inspect:'+uuid.uuid4().hex,rid=return_id,data=json.dumps({"items":inspection_items})).lastrowid)
            totals={}
            for i in inspection_items:
                group=totals.setdefault(i['return_item_id'],{'RESALABLE':0,'DAMAGED':0,'UNDER_INSPECTION':0})
                group[i['condition']]+=i['quantity']
            for line in sorted(lines,key=lambda i:i['variant_id']):
                ri=line['id'];vid=line['variant_id'];group=totals.get(ri)
                if group is None:continue
                a=group['RESALABLE'];d=group['DAMAGED'];classified=a+d
                if classified>line['inspection_qty']:raise RepositoryConflictError('Inspection quantity exceeded.')
                if classified:
                    _effect(con,actor,bid,model.branch_id,vid,-classified,'RETURN_INSPECTION',return_id,f'inspection:{aid}:{ri}:inspection',bucket='INSPECTION',return_item=ri)
                    if a:_effect(con,actor,bid,model.branch_id,vid,a,'RETURN_RESTOCK',aid,f'inspection:{aid}:{ri}:available',return_item=ri)
                    if d:_effect(con,actor,bid,model.branch_id,vid,d,'RETURN_INSPECTION',aid,f'inspection:{aid}:{ri}:damaged',bucket='DAMAGED',return_item=ri)
                hist=line['inspection_history_json'] or []
                if isinstance(hist,str):hist=json.loads(hist)
                hist.append(dict(inspection_id=aid,actor_user_id=actor.user_id,**group))
                _exec(con,'''UPDATE sale_return_items SET inspection_qty=inspection_qty-:n,resalable_qty=resalable_qty+:a,damaged_qty=damaged_qty+:d,inspected_by_user_id=:uid,inspected_at=UTC_TIMESTAMP(6),inspection_history_json=:hist WHERE business_id=:bid AND id=:ri''',n=classified,a=a,d=d,uid=actor.user_id,hist=json.dumps(hist),bid=bid,ri=ri)
            _,_,data,_=_return_info(con,actor,bid,return_id)
            return _complete(con,p,{'data':data})


    def get_product_request_submission_context(self,*,actor):
        with _connection(actor,PRODUCT_REQUEST_SUBMIT) as (con,bid):
            scope=_scope(con,actor,bid,actor.principal.branch_id,active=True)
            return dict(branch_scope=scope,business_branch_count=1)

    def submit_product_request_atomic(self,*,actor,request,reason,requested_payload):
        with _connection(actor,PRODUCT_REQUEST_SUBMIT,write=True) as (con,bid):
            branch=actor.principal.branch_id
            _scope(con,actor,bid,branch,active=True,lock=True)
            validate_catalog_submission(actor.principal,request.change_type,is_shared_catalog=True)
            if len(reason)>500:raise ValueError('Reason exceeds 500 characters.')
            payload,pid,vid=_catalog_request_payload(con,actor,bid,request.change_type,requested_payload,approval=False)
            rid=int(_exec(con,'''INSERT INTO catalog_change_requests(business_id,branch_id,requester_user_id,request_type,target_product_id,target_variant_id,proposed_values_json) VALUES(:bid,:branch,:uid,:kind,:pid,:vid,:payload)''',bid=bid,branch=branch,uid=actor.user_id,kind=_CHANGE_TO_DB[request.change_type],pid=pid,vid=vid,payload=json.dumps({'reason':reason,'payload':payload},ensure_ascii=False)).lastrowid)
            return {'data':_catalog_request_data(_catalog_request_row(con,actor,bid,rid))}

    def get_product_request(self,*,actor,request_id):
        perm=_catalog_request_permission(actor)
        with _connection(actor,perm) as (con,bid):
            r=_catalog_request_row(con,actor,bid,request_id)
            return dict(_catalog_request_data(r),request=_catalog_request_model(r))

    def list_product_requests(self,*,actor,status):
        with _connection(actor,_catalog_request_permission(actor)) as (con,bid):
            q='SELECT * FROM catalog_change_requests WHERE business_id=:bid'
            if actor.principal.role is not Role.OWNER:q+=' AND branch_id=:branch'
            if status is not None:q+=' AND status=:status'
            return tuple(dict(_catalog_request_data(r),request=_catalog_request_model(r)) for r in _rows(con,q+' ORDER BY id DESC',bid=bid,branch=actor.principal.branch_id,status=None if status is None else ProductRequestStatus(status).name))

    def comment_product_request_atomic(self,*,actor,request_id,comment):
        with _connection(actor,PRODUCT_REQUEST_COMMENT,write=True) as (con,bid):
            r=_catalog_request_row(con,actor,bid,request_id,lock=True)
            model=_catalog_request_model(r)
            validate_catalog_comment(actor.principal,model,comment)
            if model.status is not ProductRequestStatus.PENDING:raise RepositoryConflictError('Request is no longer pending.')
            if len(comment)>1000:raise ValueError('Comment exceeds 1000 characters.')
            history=_json_value(r['review_history_json'],[]);history.append({'action':'COMMENT','actor_user_id':actor.user_id,'comment':comment,'at':datetime.now(timezone.utc).isoformat()})
            _exec(con,'''UPDATE catalog_change_requests SET manager_reviewer_id=:uid,manager_comment=:comment,manager_reviewed_at=UTC_TIMESTAMP(6),review_history_json=:hist WHERE business_id=:bid AND id=:rid''',uid=actor.user_id,comment=comment,hist=json.dumps(history),bid=bid,rid=request_id)
            _exec(con,'''INSERT INTO approval_decisions(business_id,catalog_request_id,actor_user_id,action,comment_text) VALUES(:bid,:rid,:uid,'COMMENT',:comment)''',bid=bid,rid=request_id,uid=actor.user_id,comment=comment)
            return {'data':_catalog_request_data(_catalog_request_row(con,actor,bid,request_id))}

    def decide_product_request_atomic(self,*,actor,request_id,approved,rejection_reason):
        with _connection(actor,PRODUCT_CATALOG_APPROVAL,write=True) as (con,bid):
            r=_catalog_request_row(con,actor,bid,request_id,lock=True);model=_catalog_request_model(r)
            if model.status is not ProductRequestStatus.PENDING:raise RepositoryConflictError('Request already decided.')
            if approved:
                validate_catalog_approval(actor.principal,model)
                payload=_json_value(r['proposed_values_json'],{})['payload']
                proposal,pid,vid=_catalog_request_payload(con,actor,bid,model.change_type,payload,approval=True)
                if pid!=r['target_product_id'] or vid!=r['target_variant_id']:raise RepositoryConflictError('Stored target mismatch.')
                repo=MySQLCatalogRepository()
                if model.change_type is ProductChangeType.ADD_PRODUCT:repo.create_product_atomic(actor=actor,data=proposal,_con=con)
                elif model.change_type is ProductChangeType.MODIFY_PRODUCT:repo.update_product_atomic(actor=actor,product_id=pid,data=proposal,_con=con)
                elif model.change_type is ProductChangeType.ADD_VARIANT:repo.create_variant_atomic(actor=actor,data=proposal,_con=con)
                else:repo.update_variant_atomic(actor=actor,product_id=pid,variant_id=vid,data=proposal,_con=con)
            else:
                validate_catalog_rejection(actor.principal,model,rejection_reason)
                if len(rejection_reason)>500:raise ValueError('Reason exceeds 500 characters.')
            status='APPROVED' if approved else 'REJECTED'; action='APPROVE' if approved else 'REJECT'
            _exec(con,'''UPDATE catalog_change_requests SET status=:status,owner_reviewer_id=:uid,rejection_reason=:reason,decided_at=UTC_TIMESTAMP(6) WHERE business_id=:bid AND id=:rid''',status=status,uid=actor.user_id,reason=rejection_reason,bid=bid,rid=request_id)
            _exec(con,'''INSERT INTO approval_decisions(business_id,catalog_request_id,actor_user_id,action,comment_text) VALUES(:bid,:rid,:uid,:action,:reason)''',bid=bid,rid=request_id,uid=actor.user_id,action=action,reason=rejection_reason)
            return {'data':_catalog_request_data(_catalog_request_row(con,actor,bid,request_id))}


def install_local_mysql_operations(app):
    url=make_url(app.config['SQLALCHEMY_DATABASE_URI'])
    if app.config['APP_ENV']!='development' or url.drivername!='mysql+mysqlconnector' or url.database!='branchwise' or url.host not in ('localhost','127.0.0.1','::1'):
        raise ValueError('Local operations adapter requires development + local branchwise.')
    return install_operations_repository(app,MySQLOperationsRepository())
