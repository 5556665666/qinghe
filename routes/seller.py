"""卖家端智慧经营中心路由

覆盖 5 大能力：
1. 门店体系与门店切换（总店 / 分店，支持全部门店汇总视图）
2. 总结性可视化报表（趋势、品类构成、门店对比、商品排行）
3. AI 经营分析与计划（接入大模型，未配 Key 时本地规则兜底）
4. 智能预警（补库存 / 多进货 / 少进货 / 清库存 四档预测）
5. 买家群像与客户分析
"""
from collections import Counter
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import desc, func

import ai_service
from models import (
    AlertHandle,
    Category,
    Order,
    OrderItem,
    Product,
    Review,
    Shop,
    Store,
    StoreStock,
    User,
    UserBehavior,
    UserRole,
    date_bucket,
    db,
)

seller_bp = Blueprint("seller", __name__)

# 计入营收的订单状态
PAID_STATUSES = ["paid", "shipped", "completed", "delivered"]

# 订单状态中文文案，卖家端订单页与前端保持一致
ORDER_STATUS_TEXT = {
    "pending": "待支付",
    "paid": "待发货",
    "shipped": "已发货",
    "completed": "已完成",
    "cancelled": "已取消",
}


# ---------------------------------------------------------------------------
# 公共辅助
# ---------------------------------------------------------------------------

def _require_seller():
    """校验当前登录用户是卖家，并返回其店铺。"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return None, None, (jsonify({"error": "无权访问"}), 403)

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        shop = Shop(
            owner_id=current_user_id,
            shop_name=f"{user.username}的店铺",
            description="欢迎来到我的店铺",
        )
        db.session.add(shop)
        db.session.commit()
    return user, shop, None


def _resolve_store(shop, store_id):
    """解析门店参数；store_id 为空表示「全部门店」。"""
    if not store_id:
        return None
    store = Store.query.get(int(store_id))
    if not store or store.shop_id != shop.id:
        return None
    return store


def _store_condition(store):
    """门店销售归属条件。

    历史订单可能没有 store_id，统一归属到总店，保证「各分店之和 == 全部门店」。
    """
    if store.store_type == "flagship":
        return db.or_(Order.store_id == store.id, Order.store_id.is_(None))
    return Order.store_id == store.id


def _scoped_order_items(shop, store):
    """返回 (OrderItem, Order) 查询，已限制在当前店铺 / 门店范围内。"""
    query = (
        db.session.query(OrderItem, Order)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(Product.shop_id == shop.id)
    )
    if store is not None:
        query = query.filter(_store_condition(store))
    return query


def _period_metrics(shop, store, start, end):
    """统计某个时间窗口的营业额、订单数、客单价。"""
    query = (
        db.session.query(
            func.sum(OrderItem.subtotal),
            func.count(func.distinct(Order.id)),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(
            Product.shop_id == shop.id,
            Order.created_at >= start,
            Order.created_at < end,
            Order.status.in_(PAID_STATUSES),
        )
    )
    if store is not None:
        query = query.filter(_store_condition(store))

    revenue, orders = query.one()
    revenue = float(revenue or 0)
    orders = int(orders or 0)
    return {
        "revenue": round(revenue, 2),
        "orders": orders,
        "avg_order_value": round(revenue / orders, 2) if orders else 0,
    }


def _growth(current, previous):
    """环比增长率（%）。"""
    if not previous:
        return 100.0 if current else 0.0
    return round((current - previous) / previous * 100, 1)


CITY_KEYWORDS = [
    "北京", "上海", "广州", "深圳", "杭州", "成都", "南京", "武汉",
    "西安", "重庆", "苏州", "天津", "长沙", "郑州", "东莞", "青岛",
]


def _extract_city(address):
    if not address:
        return "未知"
    for city in CITY_KEYWORDS:
        if city in address:
            return city
    return "其他"


def _age_bucket(age):
    if not age:
        return "未知"
    if age < 25:
        return "24岁以下"
    if age < 35:
        return "25-34岁"
    if age < 45:
        return "35-44岁"
    if age < 55:
        return "45-54岁"
    return "55岁以上"


def _spend_tier(amount):
    if amount >= 8000:
        return "高价值客户"
    if amount >= 3000:
        return "中价值客户"
    return "普通客户"


# ---------------------------------------------------------------------------
# 1. 门店体系 / 门店切换
# ---------------------------------------------------------------------------

@seller_bp.route("/stores", methods=["GET"])
@jwt_required()
def list_stores():
    """门店列表 + 每个门店的经营概览 + 全部门店汇总。"""
    _, shop, error = _require_seller()
    if error:
        return error

    now = datetime.utcnow()
    start = now - timedelta(days=30)
    prev_start = now - timedelta(days=60)

    stores = (
        Store.query.filter_by(shop_id=shop.id)
        .order_by(Store.store_type.desc(), Store.id.asc())
        .all()
    )

    # 一次查出近 60 天所有订单归属，避免按门店逐个查库
    order_rows = (
        db.session.query(Order.id, Order.store_id, Order.buyer_id, Order.created_at, OrderItem.subtotal)
        .join(OrderItem, Order.id == OrderItem.order_id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(
            Product.shop_id == shop.id,
            Order.created_at >= prev_start,
            Order.status.in_(PAID_STATUSES),
        )
        .all()
    )

    # 门店库存 / 在售商品数
    stock_rows = (
        db.session.query(
            StoreStock.store_id,
            func.count(StoreStock.product_id),
            func.sum(StoreStock.stock),
            func.sum(StoreStock.sales),
        )
        .filter(StoreStock.store_id.in_([s.id for s in stores]))
        .group_by(StoreStock.store_id)
        .all()
    )
    stock_map = {
        row[0]: {"product_count": row[1] or 0, "stock": int(row[2] or 0), "sales": int(row[3] or 0)}
        for row in stock_rows
    }

    def aggregate(store):
        """统计单个门店近 30 天 / 前 30 天的核心指标。"""
        cur_rev = cur_orders = prev_rev = 0
        cur_ids, prev_ids = set(), set()
        for order_id, order_store_id, _buyer, created_at, subtotal in order_rows:
            if store is not None:
                belongs = order_store_id == store.id or (
                    store.store_type == "flagship" and order_store_id is None
                )
                if not belongs:
                    continue
            if created_at >= start:
                cur_rev += subtotal or 0
                cur_ids.add(order_id)
            else:
                prev_rev += subtotal or 0
                prev_ids.add(order_id)
        cur_orders = len(cur_ids)
        return {
            "revenue": round(cur_rev, 2),
            "orders": cur_orders,
            "avg_order_value": round(cur_rev / cur_orders, 2) if cur_orders else 0,
            "revenue_growth": _growth(cur_rev, prev_rev),
            "order_growth": _growth(cur_orders, len(prev_ids)),
        }

    result = []
    for store in stores:
        stats = aggregate(store)
        extra = stock_map.get(store.id, {"product_count": 0, "stock": 0, "sales": 0})
        item = store.to_dict()
        item.update(
            {
                "revenue": stats["revenue"],
                "orders": stats["orders"],
                "avg_order_value": stats["avg_order_value"],
                "revenue_growth": stats["revenue_growth"],
                "order_growth": stats["order_growth"],
                "product_count": extra["product_count"],
                "stock": extra["stock"],
                "sales": extra["sales"],
            }
        )
        result.append(item)

    overall = aggregate(None)
    overall_stats = {
        "store_count": len(stores),
        "product_count": Product.query.filter_by(shop_id=shop.id, status="active").count(),
        "stock": sum(v["stock"] for v in stock_map.values()),
        "sales": sum(v["sales"] for v in stock_map.values()),
        **overall,
    }

    return (
        jsonify(
            {
                "shop": shop.to_dict(),
                "stores": result,
                "overall": overall_stats,
            }
        ),
        200,
    )


# ---------------------------------------------------------------------------
# 2. 总结性可视化报表
# ---------------------------------------------------------------------------

@seller_bp.route("/report", methods=["GET"])
@jwt_required()
def business_report():
    """报表数据：概览 + 趋势 + 品类构成 + 门店对比 + 商品排行。"""
    _, shop, error = _require_seller()
    if error:
        return error

    store = _resolve_store(shop, request.args.get("store_id"))
    days = request.args.get("days", 30, type=int)
    now = datetime.utcnow()
    start = now - timedelta(days=days)
    prev_start = now - timedelta(days=days * 2)

    current = _period_metrics(shop, store, start, now)
    previous = _period_metrics(shop, store, prev_start, start)

    # 每日趋势（补齐没有订单的日期，图表才不会断）
    trend_query = (
        db.session.query(
            date_bucket(Order.created_at).label("date"),
            func.sum(OrderItem.subtotal).label("revenue"),
            func.count(func.distinct(Order.id)).label("orders"),
        )
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(
            Product.shop_id == shop.id,
            Order.created_at >= start,
            Order.status.in_(PAID_STATUSES),
        )
    )
    if store is not None:
        trend_query = trend_query.filter(_store_condition(store))

    daily_rows = (
        trend_query.group_by(date_bucket(Order.created_at)).order_by("date").all()
    )
    raw_trend = {
        str(row[0]): {"revenue": float(row[1] or 0), "orders": int(row[2] or 0)}
        for row in daily_rows
    }

    trend = []
    for i in range(days):
        day = (now - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        record = raw_trend.get(day, {"revenue": 0.0, "orders": 0})
        trend.append({"date": day, "revenue": round(record["revenue"], 2), "orders": record["orders"]})

    # 品类构成
    category_query = (
        db.session.query(Category.name, func.sum(OrderItem.subtotal))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .filter(
            Product.shop_id == shop.id,
            Order.created_at >= start,
            Order.status.in_(PAID_STATUSES),
        )
    )
    if store is not None:
        category_query = category_query.filter(_store_condition(store))

    category_rows = (
        category_query.group_by(Category.name)
        .order_by(desc(func.sum(OrderItem.subtotal)))
        .all()
    )
    total_category_revenue = sum(float(row[1] or 0) for row in category_rows) or 1
    category_share = [
        {
            "name": row[0],
            "revenue": round(float(row[1] or 0), 2),
            "share": round(float(row[1] or 0) / total_category_revenue * 100, 1),
        }
        for row in category_rows
    ]

    # 商品销售排行（含环比）
    product_rank = _product_rank(shop, store, start, now, prev_start, limit=10)

    # 门店对比（不受当前门店筛选影响，始终给全店数据）
    store_compare = []
    for item in (Store.query.filter_by(shop_id=shop.id).order_by(Store.id).all()):
        stats = _period_metrics(shop, item, start, now)
        prev = _period_metrics(shop, item, prev_start, start)
        store_compare.append(
            {
                "store_id": item.id,
                "store_name": item.store_name,
                "store_type": item.store_type,
                "revenue": stats["revenue"],
                "orders": stats["orders"],
                "avg_order_value": stats["avg_order_value"],
                "revenue_growth": _growth(stats["revenue"], prev["revenue"]),
            }
        )

    # 支付方式与下单时段
    pay_rows = (
        db.session.query(Order.payment_method, func.count(func.distinct(Order.id)))
        .select_from(Order)
        .join(OrderItem, Order.id == OrderItem.order_id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(Product.shop_id == shop.id, Order.created_at >= start)
        .group_by(Order.payment_method)
        .all()
    )
    # 下单时段：在 Python 侧按小时聚合，避免 DATEPART 这类 SQL Server 专用函数
    hour_counter = Counter(
        order.created_at.hour
        for order in (
            db.session.query(Order)
            .join(OrderItem, Order.id == OrderItem.order_id)
            .join(Product, OrderItem.product_id == Product.id)
            .filter(Product.shop_id == shop.id, Order.created_at >= start)
            .distinct()
            .all()
        )
        if order.created_at
    )
    hour_rows = sorted(hour_counter.items())

    # 滞销商品（近 30 天零销量）
    sold_ids = {row["product_id"] for row in product_rank}
    slow_products = []
    for product in _products_in_scope(shop, store):
        if product.id not in sold_ids:
            slow_products.append(
                {
                    "id": product.id,
                    "name": product.name,
                    "stock": _stock_of(shop, store, product),
                }
            )
    slow_products.sort(key=lambda x: x["stock"], reverse=True)

    return (
        jsonify(
            {
                "store": store.to_dict() if store else None,
                "scope": "全部门店" if store is None else store.store_name,
                "days": days,
                "summary": {
                    "revenue": current["revenue"],
                    "orders": current["orders"],
                    "avg_order_value": current["avg_order_value"],
                    "revenue_growth": _growth(current["revenue"], previous["revenue"]),
                    "order_growth": _growth(current["orders"], previous["orders"]),
                    "product_count": len(_products_in_scope(shop, store)),
                    "stock_total": sum(_stock_of(shop, store, p) for p in _products_in_scope(shop, store)),
                },
                "trend": trend,
                "category_share": category_share,
                "product_rank": product_rank,
                "store_compare": store_compare,
                "payment_dist": [
                    {"method": row[0] or "未知", "count": int(row[1] or 0)} for row in pay_rows
                ],
                "hour_dist": [
                    {"hour": int(row[0] or 0), "count": int(row[1] or 0)} for row in hour_rows
                ],
                "slow_products": slow_products[:8],
            }
        ),
        200,
    )


def _products_in_scope(shop, store):
    """当前范围内的商品：指定门店时取其门店库存对应的商品，否则取全店在售商品。"""
    if store is None:
        return Product.query.filter_by(shop_id=shop.id, status="active").all()

    product_ids = [
        row[0] for row in db.session.query(StoreStock.product_id).filter_by(store_id=store.id).all()
    ]
    if not product_ids:
        return []
    return Product.query.filter(Product.id.in_(product_ids), Product.status == "active").all()


def _stock_of(shop, store, product):
    """商品在指定门店的库存；全部门店视图则取门店库存合计。"""
    if store is not None:
        row = StoreStock.query.filter_by(store_id=store.id, product_id=product.id).first()
        return row.stock if row else 0
    total = (
        db.session.query(func.sum(StoreStock.stock))
        .filter(StoreStock.product_id == product.id)
        .scalar()
    )
    return int(total or 0)


def _safety_stock_of(shop, store, product):
    """商品的安全库存线（门店维度取该店阈值，全店维度取各门店合计）。"""
    if store is not None:
        row = StoreStock.query.filter_by(store_id=store.id, product_id=product.id).first()
        return row.safety_stock if row else 0
    total = (
        db.session.query(func.sum(StoreStock.safety_stock))
        .filter(StoreStock.product_id == product.id)
        .scalar()
    )
    return int(total or 0)


def _product_rank(shop, store, start, end, prev_start, limit=10):
    """商品销售排行 + 环比增长。"""
    sales = {}
    for item, order in _scoped_order_items(shop, store).filter(
        Order.created_at >= prev_start, Order.created_at < end, Order.status.in_(PAID_STATUSES)
    ).all():
        entry = sales.setdefault(
            item.product_id, {"sales": 0, "revenue": 0.0, "prev_sales": 0}
        )
        if order.created_at >= start:
            entry["sales"] += item.quantity
            entry["revenue"] += item.subtotal or 0
        else:
            entry["prev_sales"] += item.quantity

    ranked = sorted(
        sales.items(), key=lambda kv: kv[1]["revenue"], reverse=True
    )[:limit]

    result = []
    for product_id, data in ranked:
        product = Product.query.get(product_id)
        if not product:
            continue
        result.append(
            {
                "product_id": product_id,
                "name": product.name,
                "category_name": product.category.name if product.category else "",
                "sales": data["sales"],
                "revenue": round(data["revenue"], 2),
                "growth": _growth(data["sales"], data["prev_sales"]),
                "stock": _stock_of(shop, store, product),
            }
        )
    return result


# ---------------------------------------------------------------------------
# 3. 智能预警
# ---------------------------------------------------------------------------

@seller_bp.route("/alerts", methods=["GET"])
@jwt_required()
def smart_alerts():
    """智能预警：结合销量趋势 + 库存周转 + 同品类市场热度，输出四档进货建议。

    `status` 控制返回范围：pending 待处理（默认）/ handled 已处理 / all 全部。
    `counts` 只统计待处理数量，卖家能一眼看到还剩多少事要做。
    """
    _, shop, error = _require_seller()
    if error:
        return error

    store = _resolve_store(shop, request.args.get("store_id"))
    status = (request.args.get("status") or "pending").strip()
    if status not in ("pending", "handled", "all"):
        status = "pending"

    alerts, all_counts, health_score = _compute_alerts(shop, store)

    # 标注每条预警的最近处理记录，供前端区分「待处理 / 已处理」
    handled_map = _handled_map(shop)
    for alert in alerts:
        record = handled_map.get(alert["product_id"])
        alert["handled"] = (
            record.to_dict() if _alert_is_handled(record, alert["level"]) else None
        )

    pending_alerts = [a for a in alerts if not a["handled"]]
    handled_alerts = [a for a in alerts if a["handled"]]

    if status == "handled":
        visible = handled_alerts
    elif status == "all":
        visible = alerts
    else:
        visible = pending_alerts

    pending_counts = {
        level: sum(1 for a in pending_alerts if a["level"] == level)
        for level in all_counts
    }

    return (
        jsonify(
            {
                "store": store.to_dict() if store else None,
                "scope": "全部门店" if store is None else store.store_name,
                "status": status,
                "counts": pending_counts,
                "all_counts": all_counts,
                "pending_count": len(pending_alerts),
                "handled_count": len(handled_alerts),
                "total_count": len(alerts),
                "health_score": health_score,
                "alerts": visible,
            }
        ),
        200,
    )


def _compute_alerts(shop, store):
    """计算智能预警结果，供预警接口与 AI 分析共用。"""
    now = datetime.utcnow()
    last7 = now - timedelta(days=7)
    prev7 = now - timedelta(days=14)
    last30 = now - timedelta(days=30)

    # 市场热度：全平台近 7 天各品类销量，用作品类景气度参照
    market_rows = (
        db.session.query(Category.name, func.sum(OrderItem.quantity))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .filter(Order.created_at >= last7, Order.status.in_(PAID_STATUSES))
        .group_by(Category.name)
        .all()
    )
    market_map = {row[0]: float(row[1] or 0) for row in market_rows}
    market_peak = max(market_map.values()) if market_map else 1

    products = _products_in_scope(shop, store)

    # 批量取出各商品近 30 天销量，避免逐个商品查库
    sales_map = {}
    for item, order in _scoped_order_items(shop, store).filter(
        Order.created_at >= last30, Order.status.in_(PAID_STATUSES)
    ).all():
        entry = sales_map.setdefault(item.product_id, {"last7": 0, "prev7": 0, "last30": 0})
        if order.created_at >= last7:
            entry["last7"] += item.quantity
        elif order.created_at >= prev7:
            entry["prev7"] += item.quantity
        entry["last30"] += item.quantity

    alerts = []
    for product in products:
        data = sales_map.get(product.id, {"last7": 0, "prev7": 0, "last30": 0})
        stock = _stock_of(shop, store, product)
        avg_daily = round(data["last30"] / 30, 2)
        turnover_days = round(stock / avg_daily, 1) if avg_daily > 0 else None
        growth = _growth(data["last7"], data["prev7"])
        market_heat = market_map.get(
            product.category.name if product.category else "", 0
        )
        heat_score = round(market_heat / market_peak * 100, 0) if market_peak else 0

        # 四档分类
        if data["last30"] == 0 and stock > 0:
            level, level_text, reason = "clear", "建议清库存", "近 30 天零销量，库存积压占用资金"
        elif stock <= 5 or (turnover_days is not None and turnover_days < 7):
            level, level_text = "urgent", "紧急补货"
            reason = (
                f"库存仅剩 {stock} 件"
                if stock <= 5
                else f"按当前日均 {avg_daily} 件，库存只够卖 {turnover_days} 天"
            )
        elif growth >= 15 and (turnover_days is None or turnover_days < 25):
            level, level_text = "increase", "建议加购"
            reason = f"近 7 天销量环比上升 {growth}%，且品类市场热度 {int(heat_score)} 分"
        elif growth <= -20 and (turnover_days is None or turnover_days > 45):
            level, level_text = "reduce", "建议减购"
            reason = f"近 7 天销量环比下降 {abs(growth)}%，周转天数偏长"
        else:
            level, level_text, reason = "normal", "维持现状", "销量与库存处于健康区间"

        suggested_qty = 0
        if level in ("urgent", "increase"):
            suggested_qty = max(0, round(avg_daily * 30 - stock))
            if level == "increase":
                suggested_qty = round(suggested_qty * 1.2)
        elif level == "reduce":
            suggested_qty = -max(1, round(data["last30"] * 0.3))

        alerts.append(
            {
                "product_id": product.id,
                "product_name": product.name,
                "category_name": product.category.name if product.category else "",
                "stock": stock,
                "safety_stock": _safety_stock_of(shop, store, product),
                "sales_last7": data["last7"],
                "sales_prev7": data["prev7"],
                "sales_last30": data["last30"],
                "avg_daily_sales": avg_daily,
                "sales_growth": growth,
                "turnover_days": turnover_days,
                "market_heat": int(heat_score),
                "level": level,
                "level_text": level_text,
                "reason": reason,
                "suggested_qty": int(suggested_qty),
                "price": product.price,
            }
        )

    order_weight = {"urgent": 0, "increase": 1, "reduce": 2, "clear": 3, "normal": 4}
    alerts.sort(key=lambda a: (order_weight[a["level"]], -(a["sales_last30"])))

    counts = {
        "urgent": sum(1 for a in alerts if a["level"] == "urgent"),
        "increase": sum(1 for a in alerts if a["level"] == "increase"),
        "reduce": sum(1 for a in alerts if a["level"] == "reduce"),
        "clear": sum(1 for a in alerts if a["level"] == "clear"),
        "normal": sum(1 for a in alerts if a["level"] == "normal"),
    }
    total = len(alerts) or 1
    health_score = max(
        0, round(100 - counts["urgent"] / total * 60 - counts["clear"] / total * 30 - counts["reduce"] / total * 10)
    )

    return alerts, counts, health_score


# ---------------------------------------------------------------------------
# 4. 买家群像 / 客户分析
# ---------------------------------------------------------------------------

@seller_bp.route("/customers", methods=["GET"])
@jwt_required()
def customer_profile():
    """买家群像：客群结构、消费力分层、品类偏好、活跃时段、复购与流失。"""
    _, shop, error = _require_seller()
    if error:
        return error

    store = _resolve_store(shop, request.args.get("store_id"))
    days = request.args.get("days", 90, type=int)
    now = datetime.utcnow()
    start = now - timedelta(days=days)
    within30 = now - timedelta(days=30)

    # 汇总每个客户在本店的消费
    customer_map = {}
    for item, order in _scoped_order_items(shop, store).filter(
        Order.created_at >= start, Order.status.in_(PAID_STATUSES)
    ).all():
        entry = customer_map.setdefault(
            order.buyer_id,
            {"orders": set(), "spent": 0.0, "last_order": order.created_at, "categories": {}},
        )
        entry["orders"].add(order.id)
        entry["spent"] += item.subtotal or 0
        entry["last_order"] = max(entry["last_order"], order.created_at)
        cat_name = item.product.category.name if item.product and item.product.category else "未分类"
        entry["categories"][cat_name] = entry["categories"].get(cat_name, 0) + (item.subtotal or 0)

    users = {}
    if customer_map:
        users = {
            u.id: u
            for u in User.query.filter(User.id.in_(list(customer_map.keys()))).all()
        }

    gender_dist = {}
    age_dist = {}
    tier_dist = {}
    city_dist = {}
    category_pref = {}
    hour_dist = {}
    active = repeat = 0
    total_spent = 0.0
    total_orders = 0

    for user_id, data in customer_map.items():
        user = users.get(user_id)
        order_count = len(data["orders"])
        total_spent += data["spent"]
        total_orders += order_count

        gender = {"male": "男性", "female": "女性"}.get(
            user.gender if user else None, "未知"
        )
        gender_dist[gender] = gender_dist.get(gender, 0) + 1

        bucket = _age_bucket(user.age if user else None)
        age_dist[bucket] = age_dist.get(bucket, 0) + 1

        tier = _spend_tier(data["spent"])
        tier_dist[tier] = tier_dist.get(tier, 0) + 1

        city = _extract_city(user.address if user else None)
        city_dist[city] = city_dist.get(city, 0) + 1

        for name, amount in data["categories"].items():
            bucket_data = category_pref.setdefault(name, {"customers": set(), "revenue": 0.0})
            bucket_data["customers"].add(user_id)
            bucket_data["revenue"] += amount

        if order_count >= 2:
            repeat += 1
        if data["last_order"] >= within30:
            active += 1

    # 下单时段（按订单统计）
    for order in Order.query.filter(
        Order.created_at >= start, Order.status.in_(PAID_STATUSES)
    ).all():
        belongs = True
        if store is not None:
            belongs = order.store_id == store.id or (
                store.store_type == "flagship" and order.store_id is None
            )
        if not belongs or order.buyer_id not in customer_map:
            continue
        hour = order.created_at.hour
        hour_dist[hour] = hour_dist.get(hour, 0) + 1

    customer_total = len(customer_map)
    repeat_rate = round(repeat / customer_total * 100, 1) if customer_total else 0
    active_rate = round(active / customer_total * 100, 1) if customer_total else 0

    sorted_age = sorted(age_dist.items(), key=lambda x: x[1], reverse=True)
    sorted_gender = sorted(gender_dist.items(), key=lambda x: x[1], reverse=True)
    sorted_category = sorted(
        category_pref.items(),
        key=lambda x: len(x[1]["customers"]),
        reverse=True,
    )
    peak_hours = [
        h for h, _ in sorted(hour_dist.items(), key=lambda x: x[1], reverse=True)[:3]
    ]

    main_segment = "暂无足够数据"
    if sorted_age and sorted_gender:
        gender_text = sorted_gender[0][0]
        category_text = sorted_category[0][0] if sorted_category else "综合品类"
        main_segment = f"{sorted_age[0][0]}{gender_text}，偏好{category_text}"

    top_customers = sorted(
        (
            {
                "user_id": uid,
                "username": users[uid].username if uid in users else f"客户{uid}",
                "nickname": users[uid].nickname if uid in users else "",
                "spent": round(data["spent"], 2),
                "orders": len(data["orders"]),
                "tier": _spend_tier(data["spent"]),
                "city": _extract_city(users[uid].address if uid in users else None),
                "last_order": data["last_order"].strftime("%Y-%m-%d"),
            }
            for uid, data in customer_map.items()
        ),
        key=lambda x: x["spent"],
        reverse=True,
    )[:8]

    return (
        jsonify(
            {
                "store": store.to_dict() if store else None,
                "scope": "全部门店" if store is None else store.store_name,
                "days": days,
                "summary": {
                    "customer_total": customer_total,
                    "repeat_rate": repeat_rate,
                    "active_rate": active_rate,
                    "avg_order_value": round(total_spent / total_orders, 2) if total_orders else 0,
                    "avg_orders_per_customer": round(total_orders / customer_total, 1)
                    if customer_total
                    else 0,
                    "main_segment": main_segment,
                },
                "gender_dist": [{"name": k, "value": v} for k, v in gender_dist.items()],
                "age_dist": [{"name": k, "value": v} for k, v in age_dist.items()],
                "tier_dist": [{"name": k, "value": v} for k, v in tier_dist.items()],
                "city_dist": [
                    {"name": k, "value": v}
                    for k, v in sorted(city_dist.items(), key=lambda x: x[1], reverse=True)[:8]
                ],
                "category_preference": [
                    {
                        "name": name,
                        "customer_count": len(data["customers"]),
                        "revenue": round(data["revenue"], 2),
                    }
                    for name, data in sorted_category[:6]
                ],
                "hour_dist": [
                    {"hour": hour, "count": count} for hour, count in sorted(hour_dist.items())
                ],
                "peak_hours": peak_hours,
                "top_customers": top_customers,
            }
        ),
        200,
    )


# ---------------------------------------------------------------------------
# 5. AI 经营分析与计划
# ---------------------------------------------------------------------------

def _build_ai_metrics(shop, store, days=30):
    """汇总经营指标，作为 AI 分析的输入上下文。"""
    now = datetime.utcnow()
    start = now - timedelta(days=days)
    prev_start = now - timedelta(days=days * 2)

    current = _period_metrics(shop, store, start, now)
    previous = _period_metrics(shop, store, prev_start, start)

    products = _products_in_scope(shop, store)
    product_rank = _product_rank(shop, store, start, now, prev_start, limit=8)

    sales_map = {}
    for item, order in _scoped_order_items(shop, store).filter(
        Order.created_at >= start, Order.status.in_(PAID_STATUSES)
    ).all():
        entry = sales_map.setdefault(item.product_id, {"sales": 0, "revenue": 0.0})
        entry["sales"] += item.quantity
        entry["revenue"] += item.subtotal or 0

    # 滞销商品
    slow = []
    for product in products:
        data = sales_map.get(product.id, {"sales": 0, "revenue": 0.0})
        if data["sales"] == 0:
            slow.append(
                {
                    "name": product.name,
                    "stock": _stock_of(shop, store, product),
                    "sales": 0,
                }
            )
    slow.sort(key=lambda x: x["stock"], reverse=True)

    # 急需补货
    urgent = []
    for product in products:
        data = sales_map.get(product.id, {"sales": 0, "revenue": 0.0})
        stock = _stock_of(shop, store, product)
        avg_daily = round(data["sales"] / days, 2)
        if stock <= 5 or (avg_daily > 0 and stock / avg_daily < 7):
            urgent.append(
                {
                    "product_name": product.name,
                    "stock": stock,
                    "avg_daily": avg_daily,
                }
            )
    urgent.sort(key=lambda x: x["stock"])

    # 品类占比
    category_query = (
        db.session.query(Category.name, func.sum(OrderItem.subtotal))
        .select_from(OrderItem)
        .join(Order, OrderItem.order_id == Order.id)
        .join(Product, OrderItem.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .filter(
            Product.shop_id == shop.id,
            Order.created_at >= start,
            Order.status.in_(PAID_STATUSES),
        )
    )
    if store is not None:
        category_query = category_query.filter(_store_condition(store))

    category_rows = (
        category_query.group_by(Category.name)
        .order_by(desc(func.sum(OrderItem.subtotal)))
        .all()
    )
    cat_total = sum(float(row[1] or 0) for row in category_rows) or 1
    top_categories = [
        {"name": row[0], "share": round(float(row[1] or 0) / cat_total * 100, 1)}
        for row in category_rows[:5]
    ]

    # 客户指标
    customer_map = {}
    for item, order in _scoped_order_items(shop, store).filter(
        Order.created_at >= start, Order.status.in_(PAID_STATUSES)
    ).all():
        entry = customer_map.setdefault(order.buyer_id, {"orders": set(), "spent": 0.0})
        entry["orders"].add(order.id)
        entry["spent"] += item.subtotal or 0

    customer_total = len(customer_map)
    repeat = sum(1 for d in customer_map.values() if len(d["orders"]) >= 2)
    repeat_rate = round(repeat / customer_total * 100, 1) if customer_total else 0

    users = {}
    if customer_map:
        users = {u.id: u for u in User.query.filter(User.id.in_(list(customer_map.keys()))).all()}
    age_dist = {}
    for uid in customer_map:
        bucket = _age_bucket(users[uid].age if uid in users else None)
        age_dist[bucket] = age_dist.get(bucket, 0) + 1
    top_segment = ""
    if age_dist:
        top_segment = sorted(age_dist.items(), key=lambda x: x[1], reverse=True)[0][0]

    # 下单高峰时段
    hour_counter = {}
    for item, order in _scoped_order_items(shop, store).filter(
        Order.created_at >= start, Order.status.in_(PAID_STATUSES)
    ).all():
        hour_counter[order.created_at.hour] = hour_counter.get(order.created_at.hour, 0) + 1
    peak_hours = [
        hour for hour, _ in sorted(hour_counter.items(), key=lambda x: x[1], reverse=True)[:3]
    ]

    return {
        "shop_name": shop.shop_name,
        "store_name": store.store_name if store else "",
        "period_days": days,
        "revenue": current["revenue"],
        "revenue_growth": _growth(current["revenue"], previous["revenue"]),
        "orders": current["orders"],
        "avg_order_value": current["avg_order_value"],
        "active_product_count": len(products),
        "slow_product_count": len(slow),
        "urgent_count": len(urgent),
        "increase_count": 0,
        "reduce_count": 0,
        "customer_total": customer_total,
        "repeat_rate": repeat_rate,
        "top_segment": top_segment,
        "top_products": [
            {"name": p["name"], "sales": p["sales"], "growth": p["growth"]}
            for p in product_rank[:5]
        ],
        "slow_products": slow[:5],
        "urgent_restock": urgent[:5],
        "top_categories": top_categories,
        "peak_hours": peak_hours,
    }


@seller_bp.route("/ai/status", methods=["GET"])
@jwt_required()
def ai_status():
    """返回 AI 是否已启用，前端据此提示用户。"""
    _, _shop, error = _require_seller()
    if error:
        return error
    cfg = ai_service.get_ai_config()
    return (
        jsonify(
            {
                "enabled": ai_service.is_ai_enabled(),
                "model": cfg["model"] if ai_service.is_ai_enabled() else "本地规则引擎",
                "base_url": cfg["base_url"],
            }
        ),
        200,
    )


@seller_bp.route("/ai/analyze", methods=["POST"])
@jwt_required()
def ai_analyze():
    """AI 经营分析入口。

    - 不传 question：返回结构化经营诊断与行动计划（diagnosis/highlights/risks/actions）
    - 传了 question：进入自由问答模式，返回基于经营数据的 Markdown 回答（free_answer）
    未配置 Key 或调用失败时由本地规则引擎接管。
    """
    _, shop, error = _require_seller()
    if error:
        return error

    data = request.get_json() or {}
    store = _resolve_store(shop, data.get("store_id"))
    days = int(data.get("days") or 30)
    question = (data.get("question") or "").strip() or None

    metrics = _build_ai_metrics(shop, store, days)

    # 补上预警统计，让 AI 的判断依据更完整
    _alerts, alert_counts, _score = _compute_alerts(shop, store)
    metrics["increase_count"] = alert_counts["increase"]
    metrics["reduce_count"] = alert_counts["reduce"]
    metrics["clear_count"] = alert_counts["clear"]

    result = ai_service.analyze(metrics, question)
    result["metrics"] = metrics
    return jsonify(result), 200


# ---------------------------------------------------------------------------
# 6. 卖家订单管理（可操作能力）
# ---------------------------------------------------------------------------

def _seller_order_dict(order, shop):
    """卖家视角的订单结构：只保留本店商品，金额也只算本店部分。"""
    items = []
    shop_amount = 0.0
    quantity = 0
    for item in order.items:
        product = item.product
        if not product or product.shop_id != shop.id:
            continue
        images = product.to_dict().get("images") or []
        items.append(
            {
                "id": item.id,
                "product_id": item.product_id,
                "product_name": product.name,
                "image": images[0] if images else None,
                "price": item.price,
                "quantity": item.quantity,
                "subtotal": item.subtotal,
            }
        )
        shop_amount += item.subtotal or 0
        quantity += item.quantity

    return {
        "id": order.id,
        "order_no": order.order_no,
        "buyer_id": order.buyer_id,
        "buyer_name": order.buyer.username if order.buyer else "",
        "store_id": order.store_id,
        "store_name": order.store.store_name if order.store else "",
        "total_amount": order.total_amount,
        "shop_amount": round(shop_amount, 2),
        "item_count": len(items),
        "quantity": quantity,
        "status": order.status,
        "status_text": ORDER_STATUS_TEXT.get(order.status, order.status),
        "payment_method": order.payment_method,
        "shipping_address": order.shipping_address,
        "remark": order.remark,
        "carrier": order.carrier,
        "tracking_no": order.tracking_no,
        "items": items,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        "shipped_at": order.shipped_at.isoformat() if order.shipped_at else None,
        "completed_at": order.completed_at.isoformat() if order.completed_at else None,
    }


@seller_bp.route("/orders", methods=["GET"])
@jwt_required()
def list_shop_orders():
    """本店订单列表：支持门店切换、状态筛选、订单号搜索与分页。"""
    _, shop, error = _require_seller()
    if error:
        return error

    store = _resolve_store(shop, request.args.get("store_id"))
    status = (request.args.get("status") or "").strip()
    keyword = (request.args.get("keyword") or "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)

    base = (
        db.session.query(Order)
        .join(OrderItem, Order.id == OrderItem.order_id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(Product.shop_id == shop.id)
        .distinct()
    )
    if store is not None:
        base = base.filter(_store_condition(store))

    # 各状态订单数，供前端页签角标使用
    status_counts = {"all": 0}
    count_query = (
        db.session.query(Order.status, func.count(func.distinct(Order.id)))
        .join(OrderItem, Order.id == OrderItem.order_id)
        .join(Product, OrderItem.product_id == Product.id)
        .filter(Product.shop_id == shop.id)
    )
    if store is not None:
        count_query = count_query.filter(_store_condition(store))
    for row_status, count in count_query.group_by(Order.status).all():
        status_counts[row_status] = int(count or 0)
        status_counts["all"] += int(count or 0)

    query = base
    if status:
        query = query.filter(Order.status == status)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            db.or_(
                Order.order_no.like(like),
                Order.shipping_address.like(like),
                Order.buyer_id.in_(
                    db.session.query(User.id).filter(User.username.like(like))
                ),
            )
        )

    pagination = query.order_by(Order.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return (
        jsonify(
            {
                "store": store.to_dict() if store else None,
                "scope": "全部门店" if store is None else store.store_name,
                "status": status or "all",
                "status_counts": status_counts,
                "orders": [_seller_order_dict(order, shop) for order in pagination.items],
                "total": pagination.total,
                "page": page,
                "per_page": per_page,
                "pages": pagination.pages,
            }
        ),
        200,
    )


# ---------------------------------------------------------------------------
# 7. 预警处理（补货 / 忽略）
# ---------------------------------------------------------------------------

def _handled_map(shop):
    """取每个商品最近一次的预警处理记录。"""
    rows = (
        AlertHandle.query.filter_by(shop_id=shop.id)
        .order_by(AlertHandle.handled_at.asc(), AlertHandle.id.asc())
        .all()
    )
    latest = {}
    for row in rows:
        latest[row.product_id] = row
    return latest


def _alert_is_handled(record, current_level):
    """判断预警是否已被处理。

    级别与处理时一致说明情况没有变化；补货后回到「库存健康」也算处理完成；
    若级别恶化（例如补货后又缺货）则重新回到待处理列表。
    """
    if not record:
        return False
    if record.level == current_level:
        return True
    return record.action == "restock" and current_level == "normal"


@seller_bp.route("/alerts/handle", methods=["POST"])
@jwt_required()
def handle_alerts():
    """处理智能预警。

    - action=restock：一键补货，写入门店库存 store_stocks，并同步商品全店库存合计
    - action=ignore：标记为已处理（不改动库存）
    支持批量：product_ids 传数组即可一次性处理多个商品。
    """
    _, shop, error = _require_seller()
    if error:
        return error

    data = request.get_json() or {}
    action = data.get("action")
    if action not in ("restock", "ignore"):
        return jsonify({"error": "不支持的处理方式"}), 400

    raw_ids = data.get("product_ids")
    if not raw_ids:
        single = data.get("product_id")
        raw_ids = [single] if single is not None else []
    product_ids = []
    for value in raw_ids:
        try:
            product_ids.append(int(value))
        except (TypeError, ValueError):
            continue
    if not product_ids:
        return jsonify({"error": "请选择要处理的商品"}), 400

    products = Product.query.filter(
        Product.id.in_(product_ids), Product.shop_id == shop.id
    ).all()
    if not products:
        return jsonify({"error": "商品不存在或不属于当前店铺"}), 404

    store = _resolve_store(shop, data.get("store_id"))

    # 补货必须落到具体门店；全部门店视图下默认补到总店
    target_store = store
    if action == "restock" and target_store is None:
        target_store = (
            Store.query.filter_by(shop_id=shop.id, store_type="flagship").first()
            or Store.query.filter_by(shop_id=shop.id).order_by(Store.id.asc()).first()
        )
    if action == "restock" and not target_store:
        return jsonify({"error": "当前店铺还没有门店，暂时无法补货"}), 400

    alert_map = {
        item["product_id"]: item for item in _compute_alerts(shop, store)[0]
    }
    explicit_qty = data.get("quantity")
    if explicit_qty is not None:
        try:
            explicit_qty = max(0, int(explicit_qty))
        except (TypeError, ValueError):
            return jsonify({"error": "补货数量格式不正确"}), 400
    results = []

    for product in products:
        alert = alert_map.get(product.id)
        level = alert["level"] if alert else "normal"
        quantity = 0

        if action == "restock":
            if explicit_qty is not None:
                quantity = explicit_qty
            elif alert:
                quantity = max(0, int(alert.get("suggested_qty") or 0))
            if quantity <= 0:
                # 预警建议为 0 时兜底给一个月销量，保证「一键补货」一定有效果
                quantity = max(10, round((alert or {}).get("avg_daily_sales", 0) * 30))

            row = StoreStock.query.filter_by(
                store_id=target_store.id, product_id=product.id
            ).first()
            if not row:
                row = StoreStock(
                    store_id=target_store.id,
                    product_id=product.id,
                    stock=0,
                    sales=0,
                    safety_stock=0,
                )
                db.session.add(row)
            row.stock = int(row.stock or 0) + quantity
            # 安全线抬到「一周日均销量」，避免刚补完立刻又触发缺货预警
            week_need = max(10, round((alert or {}).get("avg_daily_sales", 0) * 7))
            row.safety_stock = max(int(row.safety_stock or 0), week_need)
            # Product.stock 是全店合计，只同步本次增量，买家端口径不变
            product.stock = int(product.stock or 0) + quantity

        db.session.add(
            AlertHandle(
                shop_id=shop.id,
                product_id=product.id,
                store_id=target_store.id if action == "restock" else (store.id if store else None),
                level=level,
                action=action,
                quantity=quantity,
            )
        )
        results.append(
            {
                "product_id": product.id,
                "product_name": product.name,
                "level": level,
                "quantity": quantity,
                "store_id": target_store.id if action == "restock" else None,
                "store_name": target_store.store_name if action == "restock" and target_store else "",
            }
        )

    db.session.commit()
    return (
        jsonify(
            {
                "message": f"已{'完成补货' if action == 'restock' else '标记处理'} {len(results)} 个商品",
                "action": action,
                "restocked_to": target_store.to_dict() if action == "restock" and target_store else None,
                "results": results,
            }
        ),
        200,
    )


# ---------------------------------------------------------------------------
# 8. 商品门店维度管理
# ---------------------------------------------------------------------------

@seller_bp.route("/products", methods=["GET"])
@jwt_required()
def list_shop_products():
    """本店商品列表，附带各门店库存明细，供商品管理与库存调整使用。"""
    _, shop, error = _require_seller()
    if error:
        return error

    store = _resolve_store(shop, request.args.get("store_id"))
    status = request.args.get("status", "all")
    keyword = (request.args.get("keyword") or "").strip()
    category_id = request.args.get("category_id", type=int)

    query = Product.query.filter_by(shop_id=shop.id)
    if status and status != "all":
        query = query.filter_by(status=status)
    else:
        query = query.filter(Product.status != "deleted")
    if category_id:
        query = query.filter_by(category_id=category_id)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            db.or_(Product.name.like(like), Product.tags.like(like))
        )

    products = query.order_by(Product.created_at.desc()).all()

    stores = (
        Store.query.filter_by(shop_id=shop.id)
        .order_by(Store.store_type.desc(), Store.id.asc())
        .all()
    )
    store_names = {item.id: item.store_name for item in stores}
    stock_map = {}
    if products:
        for row in (
            StoreStock.query.filter(
                StoreStock.product_id.in_([p.id for p in products])
            ).all()
        ):
            stock_map.setdefault(row.product_id, []).append(row)

    result = []
    for product in products:
        item = product.to_dict()
        item["store_stocks"] = [
            {
                "store_id": row.store_id,
                "store_name": store_names.get(row.store_id, ""),
                "stock": int(row.stock or 0),
                "sales": int(row.sales or 0),
                "safety_stock": int(row.safety_stock or 0),
            }
            for row in sorted(stock_map.get(product.id, []), key=lambda r: r.store_id)
        ]
        item["scope_stock"] = _stock_of(shop, store, product)
        item["scope_safety_stock"] = _safety_stock_of(shop, store, product)
        result.append(item)

    return (
        jsonify(
            {
                "store": store.to_dict() if store else None,
                "scope": "全部门店" if store is None else store.store_name,
                "products": result,
                "total": len(result),
            }
        ),
        200,
    )


@seller_bp.route("/products/<int:product_id>/stock", methods=["PUT"])
@jwt_required()
def update_shop_product_stock(product_id):
    """按门店维度调整库存。

    写入 store_stocks.stock，并把增量同步进 Product.stock（全店合计），
    保证买家端读取的库存口径与门店之和保持一致。
    """
    _, shop, error = _require_seller()
    if error:
        return error

    product = Product.query.get(product_id)
    if not product or product.shop_id != shop.id:
        return jsonify({"error": "商品不存在或无权操作"}), 404

    data = request.get_json() or {}
    store = _resolve_store(shop, data.get("store_id"))
    if not store:
        return jsonify({"error": "请选择要调整库存的门店"}), 400
    if data.get("stock") is None:
        return jsonify({"error": "请输入调整后的库存数量"}), 400

    try:
        new_stock = max(0, int(data["stock"]))
    except (TypeError, ValueError):
        return jsonify({"error": "库存数量格式不正确"}), 400

    row = StoreStock.query.filter_by(
        store_id=store.id, product_id=product.id
    ).first()
    if not row:
        row = StoreStock(
            store_id=store.id,
            product_id=product.id,
            stock=0,
            sales=0,
            safety_stock=0,
        )
        db.session.add(row)
        db.session.flush()

    old_stock = int(row.stock or 0)
    delta = new_stock - old_stock
    row.stock = new_stock

    if data.get("safety_stock") is not None:
        try:
            row.safety_stock = max(0, int(data["safety_stock"]))
        except (TypeError, ValueError):
            return jsonify({"error": "安全库存格式不正确"}), 400

    product.stock = max(0, int(product.stock or 0) + delta)
    db.session.commit()

    return (
        jsonify(
            {
                "message": "库存已更新",
                "delta": delta,
                "store_stock": row.to_dict(),
                "product_stock": product.stock,
            }
        ),
        200,
    )


# ---------------------------------------------------------------------------
# 8. 买家信誉与行为画像（防恶意 / 胡乱评价）
# ---------------------------------------------------------------------------

def _mask_phone(phone):
    phone = (phone or "").strip()
    if len(phone) < 7:
        return phone or "未填写"
    return f"{phone[:3]}****{phone[-4:]}"


@seller_bp.route("/buyers/<int:buyer_id>/profile", methods=["GET"])
@jwt_required()
def get_buyer_profile(buyer_id):
    """卖家查看单个买家的信誉、消费与评价行为，辅助识别恶意/胡乱评价。"""
    _, shop, error = _require_seller()
    if error:
        return error

    buyer = User.query.get(buyer_id)
    if not buyer or buyer.role != UserRole.BUYER:
        return jsonify({"error": "买家不存在"}), 404

    product_ids = [
        row[0] for row in db.session.query(Product.id).filter(Product.shop_id == shop.id).all()
    ]

    orders = []
    if product_ids:
        orders = (
            db.session.query(Order)
            .join(OrderItem, Order.id == OrderItem.order_id)
            .join(Product, OrderItem.product_id == Product.id)
            .filter(Product.shop_id == shop.id, Order.buyer_id == buyer_id)
            .distinct()
            .order_by(Order.created_at.desc())
            .all()
        )
    reviews = []
    if product_ids:
        reviews = (
            Review.query.filter(Review.user_id == buyer_id, Review.product_id.in_(product_ids))
            .order_by(Review.created_at.desc())
            .all()
        )

    if not orders and not reviews:
        return jsonify({"error": "该买家与本店暂无订单或评价往来"}), 403

    now = datetime.utcnow()
    completed_orders = [order for order in orders if order.status == "completed"]
    cancelled_orders = [order for order in orders if order.status == "cancelled"]

    # 本店消费金额与件数（只统计本店商品）
    total_spent = 0.0
    purchased_items = 0
    for order in completed_orders:
        for item in order.items:
            if item.product and item.product.shop_id == shop.id:
                total_spent += item.subtotal or 0
                purchased_items += item.quantity or 0

    review_count = len(reviews)
    avg_rating = round(sum(r.rating for r in reviews) / review_count, 1) if review_count else 0
    low_reviews = [r for r in reviews if (r.rating or 0) <= 2]
    short_reviews = [
        r
        for r in reviews
        if len((r.content or "").strip()) < 5 and not r.images
    ]
    unlinked_reviews = [r for r in reviews if not r.order_id]

    # 24 小时内连发多条评价，疑似批量刷评
    recent_cutoff = now - timedelta(hours=24)
    rapid_reviews = [r for r in reviews if r.created_at and r.created_at >= recent_cutoff]

    # 评价绑定的订单是否真的包含该商品且已完成
    invalid_reviews = []
    for review in reviews:
        if not review.order_id:
            continue
        order = Order.query.get(review.order_id)
        contains = order and any(
            item.product_id == review.product_id for item in order.items
        )
        if not order or order.buyer_id != buyer.id or not contains:
            invalid_reviews.append(review)

    # 同一商品被连续打低分
    low_product_counter = Counter(r.product_id for r in low_reviews)
    repeated_low = [pid for pid, count in low_product_counter.items() if count >= 2]

    score = 100
    flags = []

    low_ratio = len(low_reviews) / review_count if review_count else 0
    short_ratio = len(short_reviews) / review_count if review_count else 0

    if review_count >= 3 and low_ratio >= 0.4:
        score -= 20
        flags.append(
            {
                "code": "high_low_rating",
                "level": "high",
                "label": "差评占比偏高",
                "detail": f"共 {review_count} 条评价，其中 {len(low_reviews)} 条为 1-2 星，占比 {round(low_ratio * 100)}%",
                "advice": "建议核对对应订单的履约记录，必要时在回复中说明事实并保留凭证。",
            }
        )
    elif review_count >= 3 and low_ratio >= 0.25:
        score -= 10
        flags.append(
            {
                "code": "medium_low_rating",
                "level": "medium",
                "label": "差评比例需关注",
                "detail": f"1-2 星评价占比 {round(low_ratio * 100)}%，高于店铺平均水平",
                "advice": "可主动联系买家了解问题，优先解决售后诉求。",
            }
        )

    if review_count >= 3 and short_ratio >= 0.6:
        score -= 12
        flags.append(
            {
                "code": "vague_reviews",
                "level": "medium",
                "label": "空泛短评集中",
                "detail": f"{len(short_reviews)} 条评价无文字或不足 5 字，且未上传图片",
                "advice": "疑似胡乱评价，可在回复中引导买家补充具体问题，便于申诉。",
            }
        )

    if len(rapid_reviews) >= 3:
        score -= 8
        flags.append(
            {
                "code": "rapid_reviews",
                "level": "medium",
                "label": "24 小时内集中评价",
                "detail": f"近 24 小时提交 {len(rapid_reviews)} 条评价，频率异常",
                "advice": "留意是否为批量差评，建议分批核验订单与商品。",
            }
        )

    if review_count >= 3 and len(unlinked_reviews) / review_count >= 0.5:
        score -= 3
        flags.append(
            {
                "code": "unlinked_history",
                "level": "info",
                "label": "历史评价缺少订单凭证",
                "detail": f"{len(unlinked_reviews)} 条评价未绑定订单（多为历史导入数据）",
                "advice": "核验时可优先参考已绑定订单的评价。",
            }
        )

    if len(cancelled_orders) >= 2:
        score -= min(len(cancelled_orders) * 3, 12)
        flags.append(
            {
                "code": "frequent_cancel",
                "level": "medium",
                "label": "取消订单较多",
                "detail": f"本店共有 {len(cancelled_orders)} 笔订单被取消",
                "advice": "下单意愿不稳定，可在发货前再次确认需求。",
            }
        )

    if buyer.created_at and (now - buyer.created_at).days <= 7 and low_reviews:
        score -= 8
        flags.append(
            {
                "code": "new_account_low_rating",
                "level": "medium",
                "label": "新账号低分评价",
                "detail": f"账号注册不足 7 天，已出现 {len(low_reviews)} 条低分评价",
                "advice": "新号首单差评建议人工回访，确认真实交易体验。",
            }
        )

    if invalid_reviews:
        score -= 25
        flags.append(
            {
                "code": "invalid_review",
                "level": "high",
                "label": "评价与订单不匹配",
                "detail": f"{len(invalid_reviews)} 条评价绑定的订单不含该商品或订单不属于该买家",
                "advice": "属于明显异常评价，建议收集截图并通过平台申诉处理。",
            }
        )

    if repeated_low:
        score -= 10
        flags.append(
            {
                "code": "repeated_low_same_product",
                "level": "medium",
                "label": "同一商品多次低分",
                "detail": f"{len(repeated_low)} 个商品被该买家低分评价 2 次及以上",
                "advice": "优先排查商品质量或物流问题，避免同类差评继续累积。",
            }
        )

    if len(completed_orders) >= 3 and avg_rating >= 4:
        score += 5

    score = max(0, min(100, score))
    if score >= 85:
        level, level_text, level_color = "low", "信誉良好", "#52c41a"
    elif score >= 70:
        level, level_text, level_color = "medium", "需要关注", "#faad14"
    else:
        level, level_text, level_color = "high", "高风险买家", "#ff4d2d"

    # 消费行为统计（浏览 / 收藏 / 加购 / 购买）
    behavior_counter = Counter()
    last_active = None
    if product_ids:
        behaviors = (
            UserBehavior.query.filter(
                UserBehavior.user_id == buyer_id,
                UserBehavior.product_id.in_(product_ids),
            )
            .order_by(UserBehavior.created_at.desc())
            .all()
        )
        for behavior in behaviors:
            behavior_counter[behavior.behavior_type] += 1
            if not last_active and behavior.created_at:
                last_active = behavior.created_at

    recent_orders = []
    for order in orders[:10]:
        shop_amount = sum(
            (item.subtotal or 0)
            for item in order.items
            if item.product and item.product.shop_id == shop.id
        )
        recent_orders.append(
            {
                "id": order.id,
                "order_no": order.order_no,
                "status": order.status,
                "status_text": ORDER_STATUS_TEXT.get(order.status, order.status),
                "shop_amount": round(shop_amount, 2),
                "created_at": order.created_at.isoformat() if order.created_at else None,
            }
        )

    recent_reviews = [
        {
            "id": review.id,
            "product_id": review.product_id,
            "product_name": review.product.name if review.product else "",
            "order_id": review.order_id,
            "rating": review.rating,
            "content": review.content,
            "images": review.to_dict().get("images") or [],
            "seller_reply": review.seller_reply,
            "created_at": review.created_at.isoformat() if review.created_at else None,
        }
        for review in reviews[:10]
    ]

    timeline = []
    for order in orders[:8]:
        timeline.append(
            {
                "type": "order",
                "at": order.created_at.isoformat() if order.created_at else None,
                "title": f"下单 {order.order_no}",
                "detail": ORDER_STATUS_TEXT.get(order.status, order.status),
                "order_id": order.id,
            }
        )
    for review in reviews[:8]:
        timeline.append(
            {
                "type": "review",
                "at": review.created_at.isoformat() if review.created_at else None,
                "title": f"评价《{review.product.name if review.product else '-'}》",
                "detail": f"{review.rating} 星 · {(review.content or '无文字内容')[:30]}",
                "product_id": review.product_id,
                "review_id": review.id,
            }
        )
    timeline = [item for item in timeline if item["at"]]
    timeline.sort(key=lambda item: item["at"], reverse=True)

    return (
        jsonify(
            {
                "buyer": {
                    "id": buyer.id,
                    "username": buyer.username,
                    "nickname": buyer.nickname,
                    "member_level": buyer.member_level,
                    "phone": _mask_phone(buyer.phone),
                    "created_at": buyer.created_at.isoformat() if buyer.created_at else None,
                    "is_active": buyer.is_active,
                },
                "credit": {
                    "score": score,
                    "level": level,
                    "level_text": level_text,
                    "color": level_color,
                },
                "stats": {
                    "shop_orders": len(orders),
                    "completed_orders": len(completed_orders),
                    "cancelled_orders": len(cancelled_orders),
                    "total_spent": round(total_spent, 2),
                    "avg_order_value": round(total_spent / len(completed_orders), 2)
                    if completed_orders
                    else 0,
                    "purchased_items": purchased_items,
                    "review_count": review_count,
                    "avg_rating": avg_rating,
                    "low_rating_count": len(low_reviews),
                    "short_review_count": len(short_reviews),
                    "unlinked_review_count": len(unlinked_reviews),
                },
                "risk_flags": flags,
                "behavior": {
                    "view": behavior_counter.get("view", 0),
                    "collect": behavior_counter.get("collect", 0),
                    "add_cart": behavior_counter.get("add_cart", 0),
                    "purchase": behavior_counter.get("purchase", 0),
                    "last_active_at": last_active.isoformat() if last_active else None,
                },
                "recent_orders": recent_orders,
                "recent_reviews": recent_reviews,
                "timeline": timeline[:12],
            }
        ),
        200,
    )
