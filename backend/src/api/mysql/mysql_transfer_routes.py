"""Local authenticated transfer workflows over the approved MySQL schema.
No schema migration or unscoped client-provided authorization is accepted.
"""
from functools import wraps
from datetime import datetime, timezone
import json
import uuid
from flask import Blueprint, request, g
from src.core.permissions import (Role, TRANSFERS_REQUEST, TRANSFERS_APPROVE_SOURCE, TRANSFERS_DISPATCH,
                         TRANSFERS_CONFIRM_RECEIPT)
from src.core.session_auth import require_authenticated_session
from src.core.response_helpers import error_response,json_response
from src.api.routes.operations import _failure
from src.repositories.contracts import RepositoryError, RepositoryAuthorizationError, RepositoryConflictError, RepositoryNotFoundError
from src.repositories.mysql.mysql_operations_adapter import _connection,_one,_rows,_exec,_variant,_balance,_effect,_claim,_complete,_json_value
from src.rules.transfer_rules import validate_transfer,calculate_dispatch_quantities,calculate_quantity_discrepancies
from src.rules.transaction_safety_rules import TransactionOperation,create_idempotency_request

transfers_bp=Blueprint('mysql_transfers',__name__,url_prefix='/api')

def _handled(fn):
    @wraps(fn)
    def inner(*a,**kw):
        try:return fn(*a,**kw)
        except RepositoryError as e:return _failure(e)
        except (ValueError,TypeError) as e:return error_response(str(e),status_code=400)
    return inner

def _input(allowed):
    data=request.get_json(silent=True)
    if not isinstance(data,dict) or set(data)-set(allowed):raise ValueError('Invalid request fields.')
    return data

def _idem(actor,op,data):return create_idempotency_request(actor.principal,op,request.headers.get('Idempotency-Key'),data)

def _branches(con,bid,source,dest,*,lock=False,active=True):
    for branch in sorted({source,dest}):
        b=_one(con,'SELECT id,is_active FROM branches WHERE business_id=:bid AND id=:branch'+(' FOR UPDATE' if lock else ''),bid=bid,branch=branch)
        if active and not b['is_active']:raise RepositoryConflictError('One of the transfer branches is inactive.')

def _authorized(actor,t,side=None):
    if actor.principal.role is Role.OWNER:return
    b=actor.principal.branch_id
    valid=(t['source_branch_id'],t['destination_branch_id']) if side is None else (t[side+'_branch_id'],)
    if b not in valid:raise RepositoryAuthorizationError('Transfer outside authorized branch.')

def _transfer(con,bid,tid,*,lock=False):
    return _one(con,'SELECT * FROM stock_transfers WHERE business_id=:bid AND id=:tid'+(' FOR UPDATE' if lock else ''),bid=bid,tid=tid)

def _items(con,bid,tid,*,lock=False):
    return _rows(con,'SELECT * FROM stock_transfer_items WHERE business_id=:bid AND transfer_id=:tid ORDER BY variant_id'+(' FOR UPDATE' if lock else ''),bid=bid,tid=tid)

def _view(con,actor,bid,tid):
    t=_transfer(con,bid,tid);_authorized(actor,t)
    items=_items(con,bid,tid)
    data={k:t[k] for k in ('id','transfer_reference','source_branch_id','destination_branch_id','status','requested_by_user_id','approved_by_user_id','dispatched_by_user_id','received_by_user_id')}
    data['transfer_id']=tid;data['branch_id']=actor.principal.branch_id or t['source_branch_id']
    data['items']=[{k:i[k] for k in ('id','variant_id','requested_qty','dispatched_qty','received_qty','in_transit_qty','missing_qty','resolved_qty','returned_to_source_qty','written_off_qty')} for i in items]
    data['events']=_json_value(t['event_history_json'],[])
    return data

def _event(con,actor,bid,t,action,details=None):
    hist=_json_value(t['event_history_json'],[])
    item={'action':action,'actor_user_id':actor.user_id,'at':datetime.now(timezone.utc).isoformat()}
    if details is not None:item['details']=details
    hist.append(item)
    _exec(con,'UPDATE stock_transfers SET event_history_json=:hist WHERE business_id=:bid AND id=:tid',hist=json.dumps(hist),bid=bid,tid=t['id'])
    _exec(con,'''INSERT INTO audit_logs(business_id,actor_user_id,event_key,action,entity_type,entity_id,event_data_json)
      VALUES(:bid,:uid,:key,:action,'TRANSFER',:tid,:data)''',bid=bid,uid=actor.user_id,key='transfer:'+uuid.uuid4().hex,action=action,tid=t['id'],data=json.dumps(item))

def _done(con,actor,bid,tid,p,status=200):return json_response(_complete(con,p,{'data':_view(con,actor,bid,tid)},status),status_code=status)

def _replayed(replay):return json_response({**replay,'replayed':True},status_code=200)

def _transit(con,actor,bid,t,i,delta,kind,ref):
    before=i['in_transit_qty'];after=before+delta
    if not 0<=after<=4294967295 or not -2147483648<=delta<=2147483647:raise RepositoryConflictError('Transit balance conflict.')
    if delta:
        _exec(con,'''INSERT INTO inventory_movements(business_id,branch_id,variant_id,movement_type,stock_bucket,delta_qty,quantity_before,quantity_after,operation_key,source_type,source_reference,actor_user_id,transfer_item_id)
          VALUES(:bid,:branch,:vid,:kind,'IN_TRANSIT',:delta,:before,:after,:effect,'TRANSFER',:ref,:uid,:iid)''',bid=bid,branch=t['source_branch_id'],vid=i['variant_id'],kind=kind,delta=delta,before=before,after=after,effect=f'{ref}:transit:{i["id"]}',ref=ref,uid=actor.user_id,iid=i['id'])

def _available(con,actor,bid,t,i,branch,delta,kind,ref,*,bucket='AVAILABLE'):
    if delta:_effect(con,actor,bid,branch,i['variant_id'],delta,kind,ref,f'{ref}:{bucket}:{i["id"]}',bucket=bucket,transfer_item=i['id'])

@transfers_bp.get('/stock-transfers')
@require_authenticated_session
@_handled
def transfer_list():
    actor=g.authenticated_session
    with _connection(actor,TRANSFERS_REQUEST) as (con,bid):
        q='SELECT id FROM stock_transfers WHERE business_id=:bid'
        if actor.principal.role is not Role.OWNER:q+=' AND (source_branch_id=:branch OR destination_branch_id=:branch)'
        return json_response({'data':[_view(con,actor,bid,t['id']) for t in _rows(con,q+' ORDER BY id DESC',bid=bid,branch=actor.principal.branch_id)]})

@transfers_bp.get('/stock-transfers/<int:tid>')
@require_authenticated_session
@_handled
def transfer_detail(tid):
    actor=g.authenticated_session
    with _connection(actor,TRANSFERS_REQUEST) as (con,bid):return json_response({'data':_view(con,actor,bid,tid)})

@transfers_bp.post('/stock-transfers')
@require_authenticated_session
@_handled
def transfer_create():
    actor=g.authenticated_session;data=_input(('source_branch_id','destination_branch_id','items'))
    source=data.get('source_branch_id');dest=data.get('destination_branch_id');items=validate_transfer(source,dest,data.get('items'))
    if len(items)>100:raise ValueError('Maximum 100 transfer lines.')
    quantities=calculate_dispatch_quantities(items);idem=_idem(actor,TransactionOperation.TRANSFER_REQUEST,data)
    with _connection(actor,TRANSFERS_REQUEST,write=True) as (con,bid):
        _authorized(actor,{'source_branch_id':source,'destination_branch_id':dest})
        _branches(con,bid,source,dest,lock=True)
        p,replay=_claim(con,actor,idem)
        if replay is not None:return _replayed(replay)
        for vid,qty in sorted(quantities.items()):
            v=_variant(con,bid,vid,lock=True);b=_balance(con,bid,source,vid,lock=True)
            if not v['is_active'] or not v['product_active'] or qty>b['available_qty'] or qty>2147483647:raise RepositoryConflictError('Insufficient active stock at source.')
        ref='T-'+uuid.uuid4().hex
        tid=int(_exec(con,'''INSERT INTO stock_transfers(business_id,transfer_reference,request_key,source_branch_id,destination_branch_id,requested_by_user_id) VALUES(:bid,:ref,:key,:src,:dest,:uid)''',bid=bid,ref=ref,key=p['key'],src=source,dest=dest,uid=actor.user_id).lastrowid)
        for vid,qty in sorted(quantities.items()):_exec(con,'INSERT INTO stock_transfer_items(business_id,transfer_id,variant_id,requested_qty) VALUES(:bid,:tid,:vid,:qty)',bid=bid,tid=tid,vid=vid,qty=qty)
        _event(con,actor,bid,_transfer(con,bid,tid),'REQUEST_TRANSFER')
        return _done(con,actor,bid,tid,p,201)

@transfers_bp.post('/stock-transfers/<int:tid>/approve')
@transfers_bp.post('/stock-transfers/<int:tid>/dispatch')
@require_authenticated_session
@_handled
def transfer_dispatch(tid):
    actor=g.authenticated_session;_input(())
    if TRANSFERS_DISPATCH not in actor.principal.permissions:raise RepositoryAuthorizationError('Dispatch denied.')
    idem=_idem(actor,TransactionOperation.TRANSFER_DISPATCH,{'transfer_id':tid})
    with _connection(actor,TRANSFERS_APPROVE_SOURCE,write=True) as (con,bid):
        t=_transfer(con,bid,tid,lock=True);_authorized(actor,t,'source')
        p,replay=_claim(con,actor,idem)
        if replay is not None:return _replayed(replay)
        if t['status']!='PENDING':raise RepositoryConflictError('Only pending transfers may be dispatched.')
        _branches(con,bid,t['source_branch_id'],t['destination_branch_id'],lock=True)
        for i in _items(con,bid,tid,lock=True):
            v=_variant(con,bid,i['variant_id'],lock=True);qty=i['requested_qty'];ref=f'transfer-dispatch:{tid}'
            if not v['is_active'] or not v['product_active']:raise RepositoryConflictError('Inactive catalog item.')
            _available(con,actor,bid,t,i,t['source_branch_id'],-qty,'TRANSFER_DISPATCH',ref)
            _transit(con,actor,bid,t,i,qty,'TRANSFER_DISPATCH',ref)
            _exec(con,'UPDATE stock_transfer_items SET dispatched_qty=:qty,in_transit_qty=:qty WHERE business_id=:bid AND id=:iid',qty=qty,bid=bid,iid=i['id'])
        _exec(con,"UPDATE stock_transfers SET status='IN_TRANSIT',approved_by_user_id=:uid,dispatched_by_user_id=:uid,dispatched_at=UTC_TIMESTAMP(6) WHERE business_id=:bid AND id=:tid",uid=actor.user_id,bid=bid,tid=tid)
        _event(con,actor,bid,t,'DISPATCH_TRANSFER');return _done(con,actor,bid,tid,p)

@transfers_bp.post('/stock-transfers/<int:tid>/reject')
@transfers_bp.post('/stock-transfers/<int:tid>/cancel')
@require_authenticated_session
@_handled
def transfer_close(tid):
    actor=g.authenticated_session;data=_input(('reason',));reason=data.get('reason','')
    if not isinstance(reason,str) or len(reason)>500:raise ValueError('Invalid reason.')
    cancel=request.path.endswith('/cancel');op=TransactionOperation.TRANSFER_CANCELLATION if cancel else TransactionOperation.TRANSFER_REJECTION
    idem=_idem(actor,op,{'transfer_id':tid,'reason':reason})
    with _connection(actor,TRANSFERS_APPROVE_SOURCE,write=True) as (con,bid):
        t=_transfer(con,bid,tid,lock=True);_authorized(actor,t,'source')
        p,replay=_claim(con,actor,idem)
        if replay is not None:return _replayed(replay)
        if cancel and t['status']=='IN_TRANSIT':
            if actor.principal.role is not Role.OWNER:raise RepositoryAuthorizationError('Post-dispatch cancellation requires Owner.')
            if t['received_at'] is not None:raise RepositoryConflictError('Receipt recorded; resolve outstanding quantities instead.')
            if not reason.strip():raise ValueError('A reason is required for post-dispatch cancellation.')
            _branches(con,bid,t['source_branch_id'],t['destination_branch_id'],lock=True,active=False)
            for i in _items(con,bid,tid,lock=True):
                qty=i['in_transit_qty'];ref=f'transfer-cancel:{tid}'
                if qty:
                    _available(con,actor,bid,t,i,t['source_branch_id'],qty,'TRANSFER_CANCELLATION',ref)
                    _transit(con,actor,bid,t,i,-qty,'TRANSFER_CANCELLATION',ref)
                    _exec(con,'UPDATE stock_transfer_items SET returned_to_source_qty=returned_to_source_qty+:qty,in_transit_qty=0 WHERE business_id=:bid AND id=:iid',qty=qty,bid=bid,iid=i['id'])
        elif t['status']!='PENDING':raise RepositoryConflictError('Transfer cannot be closed from this state.')
        _exec(con,'UPDATE stock_transfers SET status=:status,closed_at=UTC_TIMESTAMP(6) WHERE business_id=:bid AND id=:tid',status='CANCELLED' if cancel else 'REJECTED',bid=bid,tid=tid)
        _event(con,actor,bid,t,'CANCEL_TRANSFER' if cancel else 'REJECT_TRANSFER',{'reason':reason});return _done(con,actor,bid,tid,p)

@transfers_bp.post('/stock-transfers/<int:tid>/receive')
@require_authenticated_session
@_handled
def transfer_receive(tid):
    actor=g.authenticated_session;data=_input(('items',));raw=data.get('items')
    if not isinstance(raw,list) or not raw or len(raw)>100:raise ValueError('Provide receipt items.')
    actual={}
    for i in raw:
        if not isinstance(i,dict) or set(i)!={'product_variant_id','quantity'} or type(i['product_variant_id']) is not int or i['product_variant_id']<1 or type(i['quantity']) is not int or i['quantity']<0 or i['product_variant_id'] in actual:raise ValueError('Receipt lines require unique variant IDs and nonnegative quantities.')
        actual[i['product_variant_id']]=i['quantity']
    idem=_idem(actor,TransactionOperation.TRANSFER_RECEIVING,{'transfer_id':tid,**data})
    with _connection(actor,TRANSFERS_CONFIRM_RECEIPT,write=True) as (con,bid):
        t=_transfer(con,bid,tid,lock=True);_authorized(actor,t,'destination')
        p,replay=_claim(con,actor,idem)
        if replay is not None:return _replayed(replay)
        if t['status']!='IN_TRANSIT' or t['received_at'] is not None:raise RepositoryConflictError('Only in-transit transfers without a recorded receipt may be received. Resolve any shortage separately.')
        _branches(con,bid,t['source_branch_id'],t['destination_branch_id'],lock=True)
        items=_items(con,bid,tid,lock=True);byvid={i['variant_id']:i for i in items}
        if set(actual)!=set(byvid):raise ValueError('Provide actual quantities for every line (including zero).')
        dispatched=[{'product_variant_id':i['variant_id'],'quantity':i['dispatched_qty']} for i in items]
        missing=calculate_quantity_discrepancies(dispatched,[{'product_variant_id':v,'quantity':q} for v,q in actual.items() if q])
        ref=f'transfer-receipt:{tid}'
        receipt=int(_exec(con,'''INSERT INTO transfer_receipts(business_id,transfer_id,destination_branch_id,confirmed_by_user_id,request_key) VALUES(:bid,:tid,:dest,:uid,:key)''',bid=bid,tid=tid,dest=t['destination_branch_id'],uid=actor.user_id,key=p['key']).lastrowid)
        for i in items:
            vid=i['variant_id'];qty=actual[vid];miss=missing.get(vid,0)
            _available(con,actor,bid,t,i,t['destination_branch_id'],qty,'TRANSFER_RECEIPT',ref)
            _transit(con,actor,bid,t,i,-qty,'TRANSFER_RECEIPT',ref)
            _exec(con,'INSERT INTO transfer_receipt_items(business_id,transfer_id,receipt_id,transfer_item_id,received_qty) VALUES(:bid,:tid,:rid,:iid,:qty)',bid=bid,tid=tid,rid=receipt,iid=i['id'],qty=qty)
            _exec(con,'''UPDATE stock_transfer_items SET received_qty=:qty,in_transit_qty=:miss,missing_qty=:miss,discrepancy_reported_by=CASE WHEN :miss>0 THEN :uid ELSE NULL END,discrepancy_reported_at=CASE WHEN :miss>0 THEN UTC_TIMESTAMP(6) ELSE NULL END WHERE business_id=:bid AND id=:iid''',qty=qty,miss=miss,uid=actor.user_id,bid=bid,iid=i['id'])
            if miss:_exec(con,'''INSERT INTO transfer_reconciliations(business_id,transfer_item_id,missing_qty_snapshot,reported_by_user_id,reason) VALUES(:bid,:iid,:miss,:uid,'Quantity missing at receipt')''',bid=bid,iid=i['id'],miss=miss,uid=actor.user_id)
        _exec(con,"UPDATE stock_transfers SET status=:status,received_by_user_id=:uid,received_at=UTC_TIMESTAMP(6),closed_at=CASE WHEN :status='COMPLETED' THEN UTC_TIMESTAMP(6) ELSE NULL END WHERE business_id=:bid AND id=:tid",status='IN_TRANSIT' if any(missing.values()) else 'COMPLETED',uid=actor.user_id,bid=bid,tid=tid)
        _event(con,actor,bid,t,'RECEIVE_TRANSFER',{'received':actual,'missing':missing});return _done(con,actor,bid,tid,p)

@transfers_bp.post('/stock-transfers/<int:tid>/reconcile')
@require_authenticated_session
@_handled
def transfer_reconcile(tid):
    actor=g.authenticated_session;data=_input(('product_variant_id','quantity','resolution','reason'))
    if actor.principal.role is not Role.OWNER:raise RepositoryAuthorizationError('Discrepancy reconciliation requires Owner.')
    vid=data.get('product_variant_id');qty=data.get('quantity');resolution=data.get('resolution');reason=data.get('reason')
    if type(vid) is not int or vid<1 or type(qty) is not int or qty<1 or resolution not in ('RECEIVE','RETURN_SOURCE','DAMAGED','LOST') or not isinstance(reason,str) or not reason.strip() or len(reason)>500:raise ValueError('Invalid reconciliation.')
    idem=_idem(actor,TransactionOperation.TRANSFER_RECONCILIATION,{'transfer_id':tid,**data})
    with _connection(actor,TRANSFERS_APPROVE_SOURCE,write=True) as (con,bid):
        t=_transfer(con,bid,tid,lock=True);p,replay=_claim(con,actor,idem)
        if replay is not None:return _replayed(replay)
        if t['status'] not in ('IN_TRANSIT','COMPLETED') or t['received_at'] is None:raise RepositoryConflictError('Receive transfer before reconciliation.')
        i=_one(con,'SELECT * FROM stock_transfer_items WHERE business_id=:bid AND transfer_id=:tid AND variant_id=:vid FOR UPDATE',bid=bid,tid=tid,vid=vid)
        r=_one(con,'SELECT * FROM transfer_reconciliations WHERE business_id=:bid AND transfer_item_id=:iid FOR UPDATE',bid=bid,iid=i['id'])
        if r['status']!='OPEN' or qty>i['in_transit_qty']:raise RepositoryConflictError('Resolution exceeds outstanding quantity.')
        _branches(con,bid,t['source_branch_id'],t['destination_branch_id'],lock=True,active=False)
        ref='transfer-resolve:'+uuid.uuid4().hex;kind='TRANSFER_RECONCILIATION'
        if resolution=='RECEIVE':_available(con,actor,bid,t,i,t['destination_branch_id'],qty,kind,ref);col='received_qty';rcol='resolved_received_qty'
        elif resolution=='RETURN_SOURCE':_available(con,actor,bid,t,i,t['source_branch_id'],qty,kind,ref);col='returned_to_source_qty';rcol='resolved_returned_qty'
        elif resolution=='DAMAGED':_available(con,actor,bid,t,i,t['destination_branch_id'],qty,kind,ref,bucket='DAMAGED');col='written_off_qty';rcol='resolved_damaged_qty'
        else:col='written_off_qty';rcol='resolved_lost_qty'
        _transit(con,actor,bid,t,i,-qty,kind,ref);closed=qty==i['in_transit_qty']
        _exec(con,f'UPDATE stock_transfer_items SET {col}={col}+:qty,in_transit_qty=in_transit_qty-:qty,resolved_qty=resolved_qty+:qty,discrepancy_resolved_at=CASE WHEN :closed THEN UTC_TIMESTAMP(6) ELSE NULL END WHERE business_id=:bid AND id=:iid',qty=qty,closed=closed,bid=bid,iid=i['id'])
        _exec(con,f'UPDATE transfer_reconciliations SET {rcol}={rcol}+:qty,status=:status,resolved_by_user_id=:uid,resolved_at=CASE WHEN :closed THEN UTC_TIMESTAMP(6) ELSE NULL END WHERE business_id=:bid AND id=:rid',qty=qty,status='RESOLVED' if closed else 'OPEN',uid=actor.user_id if closed else None,closed=closed,bid=bid,rid=r['id'])
        if not any(item['in_transit_qty'] for item in _items(con,bid,tid,lock=True)):
            _exec(con,"UPDATE stock_transfers SET status='COMPLETED',closed_at=COALESCE(closed_at,UTC_TIMESTAMP(6)) WHERE business_id=:bid AND id=:tid",bid=bid,tid=tid)
        _event(con,actor,bid,t,'RECONCILE_TRANSFER',data);return _done(con,actor,bid,tid,p)
