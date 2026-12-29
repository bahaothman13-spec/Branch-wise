"""BranchWise read-only detailed reports and deterministic demand decision support.

Live MySQL integration; no schema creation, external AI calls, or automatic stock
changes. Forecasts are a disclosed moving-average baseline, not an accuracy claim.
Writes require the existing cookie session + CSRF protection. All reads and writes
are scoped by server-authenticated business and branch identity.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from flask import Blueprint, Response, g, request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.config.database import db
from src.api.mysql.mysql_commerce_routes import _err, _principal
from src.core.permissions import (Role, AI_RECOMMENDATIONS, AI_DECISION_LOG,
                         REPORTS_VIEW_BRANCH, REPORTS_VIEW_BUSINESS)
from src.core.response_helpers import error_response, json_response
from src.core.session_auth import require_authenticated_session
from src.modules.forecasting.demand_forecast import calculate_demand_forecast
from src.modules.replenishment.replenishment import calculate_replenishment
from src.modules.reports.report_export import export_report_csv

ai_reports_bp = Blueprint('mysql_ai_reports', __name__, url_prefix='/api')
_THOUSANDTH = Decimal('0.001')


class AccessDenied(Exception):
    pass


class Missing(Exception):
    pass


class Conflict(Exception):
    pass


def _execute(con, sql, **kwargs):
    return con.execute(text(sql), kwargs)


def _one(con, sql, **kwargs):
    return _execute(con, sql, **kwargs).mappings().first()


def _all(con, sql, **kwargs):
    return [dict(r) for r in _execute(con, sql, **kwargs).mappings().all()]


def _date(value, *, default=None):
    if value is None:
        return default
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError('Dates must be YYYY-MM-DD.')
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError('Dates must be YYYY-MM-DD.')
    return parsed


def _integer(value, name, minimum=1, maximum=365):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'{name} must be an integer from {minimum} to {maximum}.')
    return value


def _query_id(value):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
        raise ValueError('Invalid branch ID.')
    return _integer(int(value), 'branch_id', maximum=2**63-1)


def _payload(fields):
    obj = request.get_json(silent=True)
    if not isinstance(obj, dict) or set(obj) - set(fields):
        raise ValueError('Invalid request body.')
    return obj


def _scope(con, permission, *, branch_id=None, require_branch=False, write=False):
    actor = g.authenticated_session
    bid = _principal(con, actor, permission, write=write)
    if bid is None:
        raise AccessDenied()
    if actor.principal.role is not Role.OWNER:
        if branch_id is not None and branch_id != actor.principal.branch_id:
            raise AccessDenied()
        branch_id = actor.principal.branch_id
    if require_branch and branch_id is None:
        raise ValueError('Owner must supply branch_id.')
    if branch_id is not None:
        branch = _one(con, 'SELECT id FROM branches WHERE business_id=:bid AND id=:branch',
                      bid=bid, branch=branch_id)
        if branch is None:
            raise Missing()
    return bid, branch_id


def _failure(exc):
    if isinstance(exc, AccessDenied):
        return error_response('Permission denied.', status_code=403)
    if isinstance(exc, Missing):
        return error_response('Resource not found.', status_code=404)
    if isinstance(exc, Conflict):
        return error_response('The request conflicts with current data.', status_code=409)
    if isinstance(exc, (ValueError, OverflowError)):
        return error_response('Invalid request parameters.', status_code=400)
    return _err(exc)


def _handle(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (AccessDenied, Missing, Conflict, ValueError, OverflowError,
                SQLAlchemyError) as exc:
            return _failure(exc)
    return wrapper


def _report_dates():
    today = datetime.now(timezone.utc).date()
    start = _date(request.args.get('start_date'), default=today-timedelta(days=29))
    end = _date(request.args.get('end_date'), default=today)
    if not start <= end or (end-start).days > 365 or end.year >= 9999:
        raise ValueError('Period must be at most 366 days.')
    return start, end, end+timedelta(days=1)


def _report_scope(con):
    actor = g.authenticated_session
    perm = REPORTS_VIEW_BUSINESS if actor.principal.role is Role.OWNER else REPORTS_VIEW_BRANCH
    bid, branch = _scope(con, perm, branch_id=_query_id(request.args.get('branch_id')))
    return bid, branch


def _sales_report(con, bid, branch, start, stop):
    rows = _all(con, '''SELECT s.branch_id,b.name branch_name,DATE(s.sold_at) sale_date,
        COUNT(*) sale_count,COALESCE(SUM(s.total),0) gross_sales_jod
        FROM sales s JOIN branches b ON b.id=s.branch_id AND b.business_id=s.business_id
        WHERE s.business_id=:bid AND (:branch IS NULL OR s.branch_id=:branch)
          AND s.status='COMPLETED' AND s.sold_at>=:start AND s.sold_at<:stop
        GROUP BY s.branch_id,b.name,DATE(s.sold_at)
        ORDER BY sale_date,s.branch_id''', bid=bid, branch=branch, start=start, stop=stop)
    for row in rows:
        row['sale_date'] = str(row['sale_date'])
        row['gross_sales_jod'] = str(row['gross_sales_jod'])
    return rows


def _inventory_report(con, bid, branch):
    rows = _all(con, '''SELECT b.id branch_id,b.name branch_name,v.id variant_id,
        v.variant_code sku,p.name product_name,c.name category_name,
        COALESCE(i.available_qty,0) available_qty,
        COALESCE(i.inspection_qty,0) inspection_qty,
        COALESCE(i.damaged_qty,0) damaged_qty,
        COALESCE(v.override_minimum_stock,p.minimum_stock) minimum_stock
        FROM branches b JOIN products p ON p.business_id=b.business_id AND p.is_active=1
        JOIN categories c ON c.business_id=p.business_id AND c.id=p.category_id
        JOIN product_variants v ON v.business_id=p.business_id AND v.product_id=p.id AND v.is_active=1
        LEFT JOIN inventory_balances i ON i.business_id=b.business_id AND i.branch_id=b.id AND i.variant_id=v.id
        WHERE b.business_id=:bid AND b.is_active=1 AND (:branch IS NULL OR b.id=:branch)
        ORDER BY b.name,p.name,v.variant_code LIMIT 10000''', bid=bid, branch=branch)
    for row in rows:
        row['stock_status'] = ('OUT' if row['available_qty'] == 0 else
                               'LOW' if row['available_qty'] <= row['minimum_stock'] else 'OK')
    return rows


def _branch_report(con, bid, branch, start, stop):
    rows = _all(con, '''SELECT b.id branch_id,b.name branch_name,b.is_active,
        COUNT(s.id) sale_count,COALESCE(SUM(s.total),0) gross_sales_jod
        FROM branches b LEFT JOIN sales s ON s.business_id=b.business_id
        AND s.branch_id=b.id AND s.status='COMPLETED' AND s.sold_at>=:start AND s.sold_at<:stop
        WHERE b.business_id=:bid AND (:branch IS NULL OR b.id=:branch)
        GROUP BY b.id,b.name,b.is_active ORDER BY b.id''',
        bid=bid, branch=branch, start=start, stop=stop)
    for row in rows:
        row['gross_sales_jod'] = str(row['gross_sales_jod'])
        row['is_active'] = bool(row['is_active'])
    return rows


_REPORTS = {
    'sales': (_sales_report, ['branch_id','branch_name','sale_date','sale_count','gross_sales_jod']),
    'inventory': (_inventory_report, ['branch_id','branch_name','variant_id','sku','product_name','category_name','available_qty','inspection_qty','damaged_qty','minimum_stock','stock_status']),
    'branches': (_branch_report, ['branch_id','branch_name','is_active','sale_count','gross_sales_jod']),
}


@ai_reports_bp.get('/reports/details')
@require_authenticated_session
@_handle
def report_details():
    kind = request.args.get('kind', 'sales')
    if kind not in _REPORTS:
        raise ValueError('Invalid report kind.')
    start, end, stop = _report_dates()
    with db.engine.connect() as con:
        bid, branch = _report_scope(con)
        fn, _columns = _REPORTS[kind]
        rows = fn(con, bid, branch, start, stop) if kind != 'inventory' else fn(con, bid, branch)
    return json_response({'data':{'kind':kind,'start_date':start.isoformat(),
                                  'end_date':end.isoformat(),'branch_id':branch,
                                  'currency':'JOD','sales_basis':'Completed gross sales, before returns',
                                  'rows':rows}})


@ai_reports_bp.get('/reports/export.csv')
@require_authenticated_session
@_handle
def report_export():
    kind = request.args.get('kind', 'sales')
    if kind not in _REPORTS:
        raise ValueError('Invalid export type.')
    start, end, stop = _report_dates()
    with db.engine.connect() as con:
        bid, branch = _report_scope(con)
        fn, columns = _REPORTS[kind]
        rows = fn(con, bid, branch, start, stop) if kind != 'inventory' else fn(con, bid, branch)
    payload = export_report_csv(rows, columns)
    return Response(payload, mimetype='text/csv', headers={
        'Content-Disposition':f'attachment; filename="branchwise_{kind}_{start.isoformat()}_{end.isoformat()}.csv"',
        'Cache-Control':'no-store'})


def _forecast_run(con, bid, run_id, *, lock=False):
    row = _one(con, '''SELECT id,business_id,branch_id,period_start,period_end,
                      history_start,history_end,provider,model_name,status,generated_at
                      FROM ai_forecast_runs WHERE business_id=:bid AND id=:run'''+
                      (' FOR UPDATE' if lock else ''), bid=bid, run=run_id)
    if row is None:
        raise Missing()
    return dict(row)


def _forecast_view(con, bid, run_id):
    run = _forecast_run(con, bid, run_id)
    items = _all(con, '''SELECT fi.id forecast_item_id,fi.variant_id,v.variant_code sku,p.name product_name,
        fi.predicted_demand_qty,fi.historical_net_sold_qty,fi.data_quality_status,
        fi.explanation,fi.daily_inputs_json
        FROM ai_forecast_items fi JOIN product_variants v ON v.business_id=fi.business_id AND v.id=fi.variant_id
        JOIN products p ON p.business_id=v.business_id AND p.id=v.product_id
        WHERE fi.business_id=:bid AND fi.forecast_run_id=:run ORDER BY fi.id''',bid=bid,run=run_id)
    for item in items:
        item['predicted_demand_qty'] = (str(item['predicted_demand_qty'])
                                         if item['predicted_demand_qty'] is not None else None)
        if isinstance(item['daily_inputs_json'], str):
            item['daily_inputs_json'] = json.loads(item['daily_inputs_json'])
    for field in ('period_start','period_end','history_start','history_end','generated_at'):
        if run[field] is not None:
            run[field] = str(run[field])
    run['items'] = items
    return run


@ai_reports_bp.post('/ai/forecasts')
@require_authenticated_session
@_handle
def forecast_generate():
    args = _payload(('branch_id','window_days','forecast_days'))
    window = _integer(args.get('window_days',30),'window_days',7,90)
    horizon = _integer(args.get('forecast_days',7),'forecast_days',1,90)
    branch = args.get('branch_id')
    if branch is not None:
        branch = _integer(branch,'branch_id',1,2**63-1)
    today = datetime.now(timezone.utc).date()
    hs = today-timedelta(days=window-1)
    ps = today+timedelta(days=1)
    pe = ps+timedelta(days=horizon-1)
    with db.engine.begin() as con:
        bid,branch = _scope(con,AI_RECOMMENDATIONS,branch_id=branch,require_branch=True,write=True)
        variants = _all(con, '''SELECT v.id variant_id FROM product_variants v
            JOIN products p ON p.id=v.product_id AND p.business_id=v.business_id
            WHERE v.business_id=:bid AND v.is_active=1 AND p.is_active=1
            ORDER BY v.id LIMIT 201''',bid=bid)
        if len(variants)>200:
            raise Conflict('Forecast is limited to 200 active variants per run.')
        history = _all(con, '''SELECT si.variant_id,DATE(s.sold_at) day,
            SUM(CASE WHEN si.quantity>=COALESCE(ret.returned_qty,0)
                   THEN si.quantity-COALESCE(ret.returned_qty,0) ELSE 0 END) qty,
            COUNT(DISTINCT s.id) sale_events
            FROM sales s JOIN sale_items si ON si.business_id=s.business_id AND si.sale_id=s.id
            LEFT JOIN (SELECT business_id,sale_item_id,SUM(quantity) returned_qty
                       FROM sale_return_items WHERE sale_item_id IS NOT NULL
                       GROUP BY business_id,sale_item_id) ret
                ON ret.business_id=si.business_id AND ret.sale_item_id=si.id
            WHERE s.business_id=:bid AND s.branch_id=:branch AND s.status='COMPLETED'
              AND s.sold_at>=:start AND s.sold_at<:stop
            GROUP BY si.variant_id,DATE(s.sold_at)''',
            bid=bid,branch=branch,start=hs,stop=ps)
        grouped = {}
        for h in history:
            grouped[(h['variant_id'],str(h['day']))] = (int(h['qty']),int(h['sale_events']))
        status = 'INSUFFICIENT_DATA'
        rid = int(_execute(con,'''INSERT INTO ai_forecast_runs
            (business_id,branch_id,requested_by_user_id,period_start,period_end,history_start,history_end,
             provider,model_name,status,generated_at)
            VALUES (:bid,:branch,:uid,:ps,:pe,:hs,:he,'DETERMINISTIC_BASELINE',
            'MOVING_AVERAGE_V1','PENDING',UTC_TIMESTAMP(6))''',bid=bid,branch=branch,
            uid=g.authenticated_session.user_id,ps=ps,pe=pe,hs=hs,he=today).lastrowid)
        for v in variants:
            vid=int(v['variant_id'])
            days=[]
            for k in range(window):
                day=(hs+timedelta(days=k)).isoformat()
                qty,events=grouped.get((vid,day),(0,0))
                days.append({'date':day,'quantity':qty,'sale_events':events})
            event_count=sum(d['sale_events'] for d in days)
            total=sum(d['quantity'] for d in days)
            if total>2147483647:
                raise Conflict('Historical quantity exceeds schema limits.')
            # New/rarely-sold items return no numeric demand forecast, not an invented prediction.
            enough=event_count>=3 and total>0
            prediction=None
            if enough:
                forecast=calculate_demand_forecast([d['quantity'] for d in days],horizon,window)
                prediction=Decimal(str(forecast['forecast_total'])).quantize(_THOUSANDTH,rounding=ROUND_HALF_UP)
                if prediction>=Decimal('100000000000'):
                    raise Conflict('Prediction exceeds schema limits.')
                status='SUCCEEDED'
            _execute(con,'''INSERT INTO ai_forecast_items
                (business_id,forecast_run_id,variant_id,predicted_demand_qty,historical_net_sold_qty,
                 data_quality_status,explanation,daily_inputs_json)
                 VALUES (:bid,:rid,:vid,:prediction,:sold,:quality,:explain,:days)''',
                 bid=bid,rid=rid,vid=vid,prediction=str(prediction) if prediction is not None else None,sold=total,
                 quality='SUFFICIENT' if enough else 'INSUFFICIENT',
                 explain=('Simple moving average of completed net units after linked returns, allocated to original sale days; no trend, seasonality or accuracy guarantee.'
                          if enough else 'Fewer than three completed sales in the selected history window.'),
                 days=json.dumps(days))
        _execute(con,'UPDATE ai_forecast_runs SET status=:status WHERE business_id=:bid AND id=:rid',
                 status=status,bid=bid,rid=rid)
        result=_forecast_view(con,bid,rid)
    return json_response({'data':result},status_code=201)


@ai_reports_bp.get('/ai/forecasts')
@require_authenticated_session
@_handle
def forecast_list():
    with db.engine.connect() as con:
        bid,branch=_scope(con,AI_RECOMMENDATIONS,branch_id=_query_id(request.args.get('branch_id')))
        rows=_all(con,'''SELECT id,branch_id,period_start,period_end,status,generated_at
            FROM ai_forecast_runs WHERE business_id=:bid AND (:branch IS NULL OR branch_id=:branch)
            ORDER BY id DESC LIMIT 100''',bid=bid,branch=branch)
    for r in rows:
        for field in ('period_start','period_end','generated_at'):
            if r[field] is not None:r[field]=str(r[field])
    return json_response({'data':rows})


@ai_reports_bp.get('/ai/forecasts/<int:run_id>')
@require_authenticated_session
@_handle
def forecast_get(run_id):
    with db.engine.connect() as con:
        bid,branch=_scope(con,AI_RECOMMENDATIONS)
        r=_forecast_view(con,bid,run_id)
        if branch is not None and r['branch_id']!=branch:
            raise Missing()
    return json_response({'data':r})


def _recommendation_view(con,bid,rec_id):
    row=_one(con,'''SELECT r.id,r.branch_id,r.variant_id,r.forecast_item_id,r.recommendation_type,
        r.suggested_qty,r.source_branch_id,r.suggested_supplier_id,r.stock_snapshot_qty,
        r.historical_sales_snapshot_qty,r.predicted_demand_snapshot_qty,r.explanation,
        r.supporting_data_json,r.status,r.generated_at,v.variant_code sku,p.name product_name
        FROM ai_recommendations r
        JOIN product_variants v ON v.id=r.variant_id AND v.business_id=r.business_id
        JOIN products p ON p.id=v.product_id AND p.business_id=v.business_id
        WHERE r.id=:rid AND r.business_id=:bid''',bid=bid,rid=rec_id)
    if row is None:raise Missing()
    result=dict(row)
    result['generated_at']=str(result['generated_at'])
    if result['predicted_demand_snapshot_qty'] is not None:
        result['predicted_demand_snapshot_qty']=str(result['predicted_demand_snapshot_qty'])
    if isinstance(result['supporting_data_json'],str):
        result['supporting_data_json']=json.loads(result['supporting_data_json'])
    return result


@ai_reports_bp.post('/ai/recommendations/generate')
@require_authenticated_session
@_handle
def recommendations_generate():
    body=_payload(('forecast_run_id',))
    run_id=_integer(body.get('forecast_run_id'),'forecast_run_id',1,2**63-1)
    with db.engine.begin() as con:
        bid,branch=_scope(con,AI_RECOMMENDATIONS,write=True)
        run=_forecast_run(con,bid,run_id,lock=True)
        if branch is not None and run['branch_id']!=branch:raise Missing()
        if run['status'] not in ('SUCCEEDED','INSUFFICIENT_DATA'):raise Conflict()
        if _date(str(run['period_start'])) <= datetime.now(timezone.utc).date():
            raise Conflict('Cannot generate from expired forecast.')
        created=[]
        items=_all(con,'''SELECT id,variant_id,predicted_demand_qty,historical_net_sold_qty
            FROM ai_forecast_items WHERE business_id=:bid AND forecast_run_id=:rid AND data_quality_status='SUFFICIENT'
            ORDER BY id''',bid=bid,rid=run_id)
        for item in items:
            existing=_one(con,'''SELECT id FROM ai_recommendations
                WHERE business_id=:bid AND forecast_item_id=:fid ORDER BY id LIMIT 1''',bid=bid,fid=item['id'])
            if existing:
                created.append(_recommendation_view(con,bid,existing['id']))
                continue
            bal=_one(con,'''SELECT COALESCE(available_qty,0) qty FROM inventory_balances
                WHERE business_id=:bid AND branch_id=:branch AND variant_id=:vid''',
                bid=bid,branch=run['branch_id'],vid=item['variant_id'])
            available=int(bal['qty']) if bal else 0
            demand=Decimal(str(item['predicted_demand_qty']))
            suggested=calculate_replenishment(float(demand),available)
            if suggested<=0:continue
            if suggested>4294967295:raise Conflict()
            # Choose transfer only if another branch has enough AVAILABLE surplus.
            source=_one(con,'''SELECT i.branch_id FROM inventory_balances i JOIN branches b
                ON b.id=i.branch_id AND b.business_id=i.business_id AND b.is_active=1
                JOIN product_variants v ON v.id=i.variant_id AND v.business_id=i.business_id
                JOIN products p ON p.id=v.product_id AND p.business_id=v.business_id
                WHERE i.business_id=:bid AND i.variant_id=:vid AND i.branch_id<>:branch
                  AND CAST(i.available_qty AS SIGNED)-CAST(COALESCE(v.override_minimum_stock,p.minimum_stock) AS SIGNED)>=:needed
                ORDER BY i.available_qty DESC,i.branch_id LIMIT 1''',
                bid=bid,vid=item['variant_id'],branch=run['branch_id'],needed=suggested)
            supplier=None
            if source is None:
                supplier=_one(con,'''SELECT sp.supplier_id FROM supplier_variant_prices sp
                    JOIN suppliers s ON s.id=sp.supplier_id AND s.business_id=sp.business_id AND s.is_active=1
                    WHERE sp.business_id=:bid AND sp.variant_id=:vid AND sp.is_active=1
                      AND sp.quoted_at<=:today AND (sp.valid_until IS NULL OR sp.valid_until>=:today)
                    ORDER BY sp.unit_cost,sp.supplier_id LIMIT 1''',
                    bid=bid,vid=item['variant_id'],today=datetime.now(timezone.utc).date())
            is_transfer=source is not None
            why=('Available surplus in another active branch covers the estimated shortfall.' if is_transfer
                 else 'Projected completed-sale demand exceeds available stock; purchase estimate only.')
            evidence={'algorithm':'MOVING_AVERAGE_V1','forecast_run_id':run_id,
                'period_start':str(run['period_start']),'period_end':str(run['period_end']),
                'forecast_qty':str(demand),'available_qty':available,
                'source':'completed net sales after linked returns; returns assigned to original sale day','automated_purchase':False}
            rec_id=int(_execute(con,'''INSERT INTO ai_recommendations
                (business_id,branch_id,variant_id,forecast_item_id,recommendation_type,suggested_qty,
                 source_branch_id,suggested_supplier_id,stock_snapshot_qty,historical_sales_snapshot_qty,
                 predicted_demand_snapshot_qty,explanation,supporting_data_json)
                 VALUES (:bid,:branch,:vid,:fid,:kind,:qty,:src,:supplier,:available,:history,:demand,:explain,:evidence)''',
                bid=bid,branch=run['branch_id'],vid=item['variant_id'],fid=item['id'],
                kind='TRANSFER' if is_transfer else 'PURCHASE',qty=suggested,
                src=source['branch_id'] if source else None,
                supplier=supplier['supplier_id'] if supplier else None,
                available=available,history=item['historical_net_sold_qty'],demand=str(demand),
                explain=why,evidence=json.dumps(evidence)).lastrowid)
            created.append(_recommendation_view(con,bid,rec_id))
    return json_response({'data':created,'generated_count':len(created)},status_code=201)


@ai_reports_bp.get('/ai/recommendations')
@require_authenticated_session
@_handle
def recommendations_list():
    with db.engine.connect() as con:
        bid,branch=_scope(con,AI_RECOMMENDATIONS,branch_id=_query_id(request.args.get('branch_id')))
        rows=_all(con,'''SELECT id FROM ai_recommendations WHERE business_id=:bid
            AND (:branch IS NULL OR branch_id=:branch) ORDER BY id DESC LIMIT 100''',bid=bid,branch=branch)
        results=[_recommendation_view(con,bid,row['id']) for row in rows]
    return json_response({'data':results})


@ai_reports_bp.post('/ai/recommendations/<int:rec_id>/decisions')
@require_authenticated_session
@_handle
def recommendation_decide(rec_id):
    body=_payload(('decision','reason','request_key'))
    decision=body.get('decision')
    if decision not in ('ACCEPTED','REJECTED','DEFERRED') or not isinstance(decision,str):
        raise ValueError('Invalid decision.')
    reason=body.get('reason')
    if reason is not None and (not isinstance(reason,str) or len(reason)>500):
        raise ValueError('Invalid reason.')
    key=body.get('request_key')
    if not isinstance(key,str) or not 1<=len(key)<=120 or not key.strip():
        raise ValueError('Invalid request key.')
    actor=g.authenticated_session
    with db.engine.begin() as con:
        bid,branch=_scope(con,AI_DECISION_LOG,write=True)
        recommendation=_recommendation_view(con,bid,rec_id)
        if branch is not None and recommendation['branch_id']!=branch:raise Missing()
        current=_one(con,'''SELECT id,decided_by_user_id,recommendation_id,decision,recommendation_snapshot_json
            FROM ai_recommendation_decisions WHERE business_id=:bid AND client_operation_key=:key
            FOR UPDATE''',bid=bid,key=key)
        if current:
            snap=current['recommendation_snapshot_json']
            if isinstance(snap,str):snap=json.loads(snap)
            if (current['decided_by_user_id']!=actor.user_id or current['recommendation_id']!=rec_id
                    or current['decision']!=decision or snap.get('reason')!=reason):
                raise Conflict()
            return json_response({'data':{'id':current['id'],'decision':decision},'replayed':True})
        snapshot={'recommendation_id':rec_id,'branch_id':recommendation['branch_id'],
                  'recommendation_type':recommendation['recommendation_type'],
                  'suggested_qty':recommendation['suggested_qty'],
                  'prediction':recommendation['predicted_demand_snapshot_qty'],
                  'reason':reason}
        did=int(_execute(con,'''INSERT INTO ai_recommendation_decisions
            (business_id,recommendation_id,decided_by_user_id,decision,recommendation_snapshot_json,client_operation_key)
            VALUES (:bid,:rid,:uid,:decision,:snapshot,:key)''',
            bid=bid,rid=rec_id,uid=actor.user_id,decision=decision,
            snapshot=json.dumps(snapshot),key=key).lastrowid)
        # Only a measured, evidence-based outcome can later fill actual_value.
        if recommendation['forecast_item_id'] is not None and recommendation['predicted_demand_snapshot_qty'] is not None:
            forecast=_one(con,'''SELECT fr.period_start,fr.period_end
                FROM ai_forecast_items fi JOIN ai_forecast_runs fr
                ON fr.id=fi.forecast_run_id AND fr.business_id=fi.business_id
                WHERE fi.business_id=:bid AND fi.id=:fid''',
                bid=bid,fid=recommendation['forecast_item_id'])
            if forecast:
                _execute(con,'''INSERT INTO recommendation_outcomes
                    (business_id,decision_id,metric_name,unit_code,measurement_start,measurement_end,estimated_value)
                    VALUES (:bid,:did,'net_sold_units','units',:start,:end,:estimate)''',
                    bid=bid,did=did,start=forecast['period_start'],end=forecast['period_end'],
                    estimate=recommendation['predicted_demand_snapshot_qty'])
    return json_response({'data':{'id':did,'decision':decision}},status_code=201)


@ai_reports_bp.get('/ai/decisions')
@require_authenticated_session
@_handle
def decision_list():
    with db.engine.connect() as con:
        bid,branch=_scope(con,AI_DECISION_LOG,branch_id=_query_id(request.args.get('branch_id')))
        rows=_all(con,'''SELECT d.id,d.recommendation_id,d.decided_by_user_id,d.decision,
            d.recommendation_snapshot_json,d.decided_at,r.branch_id,r.variant_id,
            o.id outcome_id,o.estimated_value,o.actual_value,o.measurement_start,o.measurement_end,o.measured_at
            FROM ai_recommendation_decisions d
            JOIN ai_recommendations r ON r.id=d.recommendation_id AND r.business_id=d.business_id
            LEFT JOIN recommendation_outcomes o ON o.decision_id=d.id AND o.business_id=d.business_id
            WHERE d.business_id=:bid AND (:branch IS NULL OR r.branch_id=:branch)
            ORDER BY d.id DESC LIMIT 100''',bid=bid,branch=branch)
    for row in rows:
        for col in ('estimated_value','actual_value'):
            if row[col] is not None:row[col]=str(row[col])
        for col in ('decided_at','measurement_start','measurement_end','measured_at'):
            if row[col] is not None:row[col]=str(row[col])
        if isinstance(row['recommendation_snapshot_json'],str):
            row['recommendation_snapshot_json']=json.loads(row['recommendation_snapshot_json'])
    return json_response({'data':rows})


@ai_reports_bp.post('/ai/decisions/<int:decision_id>/measure')
@require_authenticated_session
@_handle
def measure_outcome(decision_id):
    """Measure verified net completed-sale units only after the period ends.

    No user-submitted actual or model-generated metric is ever accepted.
    """
    body=_payload(())
    actor=g.authenticated_session
    with db.engine.begin() as con:
        bid,branch=_scope(con,AI_DECISION_LOG,write=True)
        entry=_one(con,'''SELECT d.id,d.recommendation_id,r.branch_id,r.variant_id,o.id outcome_id,
            o.measurement_start,o.measurement_end,o.actual_value
            FROM ai_recommendation_decisions d
            JOIN ai_recommendations r ON r.id=d.recommendation_id AND r.business_id=d.business_id
            JOIN recommendation_outcomes o ON o.decision_id=d.id AND o.business_id=d.business_id
            WHERE d.business_id=:bid AND d.id=:did FOR UPDATE''',bid=bid,did=decision_id)
        if entry is None or (branch is not None and entry['branch_id']!=branch):raise Missing()
        if entry['actual_value'] is not None:raise Conflict()
        today=datetime.now(timezone.utc).date()
        if _date(str(entry['measurement_end']))>=today:raise Conflict()
        stop=_date(str(entry['measurement_end']))+timedelta(days=1)
        sold=_one(con,'''SELECT COALESCE(SUM(CASE WHEN si.quantity>=COALESCE(ret.returned_qty,0)
                 THEN si.quantity-COALESCE(ret.returned_qty,0) ELSE 0 END),0) units
            FROM sale_items si JOIN sales s ON s.id=si.sale_id AND s.business_id=si.business_id
            LEFT JOIN (SELECT business_id,sale_item_id,SUM(quantity) returned_qty
                       FROM sale_return_items WHERE sale_item_id IS NOT NULL
                       GROUP BY business_id,sale_item_id) ret
                 ON ret.business_id=si.business_id AND ret.sale_item_id=si.id
            WHERE si.business_id=:bid AND si.variant_id=:vid AND s.branch_id=:branch
              AND s.status='COMPLETED' AND s.sold_at>=:start AND s.sold_at<:stop''',
            bid=bid,vid=entry['variant_id'],branch=entry['branch_id'],
            start=entry['measurement_start'],stop=stop)
        actual=int(sold['units'])
        _execute(con,'''UPDATE recommendation_outcomes SET actual_value=:actual,
            actual_source_type='SALES',actual_source_reference=:reference,
            recorded_by_user_id=:uid,measured_at=UTC_TIMESTAMP(6)
            WHERE business_id=:bid AND id=:oid AND actual_value IS NULL''',
            actual=actual,reference='verified_completed_net_sales:'+str(entry['branch_id'])+':'+str(entry['variant_id']),
            uid=actor.user_id,bid=bid,oid=entry['outcome_id'])
    return json_response({'data':{'decision_id':decision_id,'actual_net_sold_units':actual,'unit':'units'}})
