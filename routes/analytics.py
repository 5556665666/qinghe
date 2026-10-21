"""Analytics routes - 完善的数据分析功能"""
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import func, desc

from models import Order, OrderItem, Product, Shop, User, UserBehavior, UserRole, Category, db, Review, date_bucket, week_bucket

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/dashboard", methods=["GET"])
@jwt_required()
def admin_dashboard():
    """管理员数据仪表盘"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.ADMIN:
        return jsonify({"error": "无权访问"}), 403

    days = request.args.get("days", 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)

    # 概览数据
    total_users = User.query.filter(User.role == UserRole.BUYER).count()
    total_sellers = User.query.filter(User.role == UserRole.SELLER).count()
    total_products = Product.query.filter_by(status="active").count()
    total_shops = Shop.query.count()
    total_orders = Order.query.filter(Order.created_at >= start_date).count()
    total_revenue = (
        db.session.query(func.sum(Order.total_amount))
        .filter(Order.created_at >= start_date, Order.status.in_(["paid", "shipped", "completed"]))
        .scalar()
        or 0
    )

    # 每日订单趋势
    daily_orders = (
        db.session.query(
            date_bucket(Order.created_at).label("date"),
            func.count(Order.id).label("count"),
            func.sum(Order.total_amount).label("revenue"),
        )
        .filter(Order.created_at >= start_date)
        .group_by(date_bucket(Order.created_at))
        .order_by("date")
        .all()
    )

    # 热销商品排行
    top_product_sales = (
        db.session.query(
            OrderItem.product_id,
            func.sum(OrderItem.quantity).label("total_sales"),
            func.sum(OrderItem.subtotal).label("total_revenue"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.created_at >= start_date)
        .group_by(OrderItem.product_id)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(10)
        .subquery()
    )
    top_products = (
        db.session.query(
            Product,
            top_product_sales.c.total_sales,
            top_product_sales.c.total_revenue,
        )
        .join(top_product_sales, Product.id == top_product_sales.c.product_id)
        .filter(Product.status == "active")
        .all()
    )

    # 分类销售统计
    category_stats = (
        db.session.query(
            Category.id,
            Category.name,
            func.count(Product.id).label("product_count"),
            func.sum(Product.sales).label("total_sales"),
        )
        .join(Product, Category.id == Product.category_id)
        .filter(Product.status == "active")
        .group_by(Category.id, Category.name)
        .order_by(func.sum(Product.sales).desc())
        .all()
    )

    # 订单状态分布
    order_status_dist = (
        db.session.query(
            Order.status,
            func.count(Order.id).label("count"),
        )
        .filter(Order.created_at >= start_date)
        .group_by(Order.status)
        .all()
    )

    # 获取所有商品（供管理员管理）
    all_products = Product.query.order_by(Product.created_at.desc()).all()

    return (
        jsonify(
            {
                "summary": {
                    "total_users": total_users,
                    "total_sellers": total_sellers,
                    "total_products": total_products,
                    "total_shops": total_shops,
                    "total_orders": total_orders,
                    "total_revenue": round(total_revenue, 2),
                    "avg_order_value": round(total_revenue / total_orders, 2) if total_orders > 0 else 0,
                },
                "daily_orders": [
                    {
                        "date": str(row[0]),
                        "count": row[1],
                        "revenue": float(row[2]) if row[2] else 0,
                    }
                    for row in daily_orders
                ],
                "top_products": [
                    {
                        "product": product.to_dict(),
                        "total_sales": int(total_sales),
                        "total_revenue": float(total_revenue) if total_revenue else 0,
                    }
                    for product, total_sales, total_revenue in top_products
                ],
                "category_stats": [
                    {
                        "category_id": cat_id,
                        "category_name": cat_name,
                        "product_count": product_count,
                        "total_sales": int(total_sales) if total_sales else 0,
                    }
                    for cat_id, cat_name, product_count, total_sales in category_stats
                ],
                "order_status_dist": [
                    {
                        "status": status,
                        "count": count,
                        "percentage": round(count / total_orders * 100, 2) if total_orders > 0 else 0,
                    }
                    for status, count in order_status_dist
                ],
                "all_products": [product.to_dict() for product in all_products],
            }
        ),
        200,
    )


@analytics_bp.route("/seller/dashboard", methods=["GET"])
@jwt_required()
def seller_dashboard():
    """卖家数据仪表盘"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return jsonify({"error": "无权访问"}), 403

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        # 自动创建店铺
        shop = Shop(
            owner_id=current_user_id,
            shop_name=f"{user.username}的店铺",
            description="欢迎来到我的店铺",
            is_verified=False,
        )
        db.session.add(shop)
        db.session.commit()

    days = request.args.get("days", 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)

    # 概览数据
    total_products = Product.query.filter_by(shop_id=shop.id, status="active").count()
    product_ids_subquery = db.session.query(Product.id).filter_by(shop_id=shop.id)

    # 订单统计
    seller_order_items = (
        db.session.query(OrderItem, Order)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(OrderItem.product_id.in_(product_ids_subquery), Order.created_at >= start_date)
        .all()
    )

    total_orders = len({order.id for _, order in seller_order_items})
    total_revenue = sum(
        item.subtotal
        for item, order in seller_order_items
        if order.status in ["paid", "shipped", "completed", "delivered"]
    )

    # 商品销售排行
    shop_product_sales = (
        db.session.query(
            OrderItem.product_id,
            func.sum(OrderItem.quantity).label("total_sales"),
            func.sum(OrderItem.subtotal).label("total_revenue"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(OrderItem.product_id.in_(product_ids_subquery), Order.created_at >= start_date, Order.status.in_(["paid", "shipped", "completed", "delivered"]))
        .group_by(OrderItem.product_id)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(10)
        .subquery()
    )
    product_sales = (
        db.session.query(
            Product,
            shop_product_sales.c.total_sales,
            shop_product_sales.c.total_revenue,
        )
        .join(shop_product_sales, Product.id == shop_product_sales.c.product_id)
        .all()
    )

    # 低库存预警
    low_stock_products = (
        Product.query.filter(
            Product.shop_id == shop.id,
            Product.status == "active",
            Product.stock < 10,
        )
        .order_by(Product.stock.asc())
        .all()
    )

    # 销售趋势（按天）
    daily_sales = (
        db.session.query(
            date_bucket(Order.created_at).label("date"),
            func.count(Order.id).label("order_count"),
            func.sum(OrderItem.subtotal).label("revenue"),
        )
        .join(OrderItem, Order.id == OrderItem.order_id)
        .filter(OrderItem.product_id.in_(product_ids_subquery), Order.created_at >= start_date, Order.status.in_(["paid", "shipped", "completed", "delivered"]))
        .group_by(date_bucket(Order.created_at))
        .order_by("date")
        .all()
    )

    # 库存周转率分析
    inventory_turnover = []
    for product in Product.query.filter_by(shop_id=shop.id, status="active").all():
        # 计算近30天销量
        recent_sales = (
            db.session.query(func.sum(OrderItem.quantity))
            .join(Order, OrderItem.order_id == Order.id)
            .filter(OrderItem.product_id == product.id, Order.created_at >= start_date)
            .scalar()
            or 0
        )
        if product.stock > 0:
            turnover_days = round(product.stock / (recent_sales / days), 1) if recent_sales > 0 else float('inf')
        else:
            turnover_days = 0
        inventory_turnover.append({
            "product_id": product.id,
            "product_name": product.name,
            "stock": product.stock,
            "recent_sales": recent_sales,
            "turnover_days": turnover_days,
        })

    # 进货建议
    restock_suggestions = []
    for item in inventory_turnover:
        if item["turnover_days"] < 7 or (item["stock"] < 10 and item["recent_sales"] > 0):
            # 建议进货量 = 日均销量 * 30天 - 当前库存
            avg_daily_sales = item["recent_sales"] / days if days > 0 else 0
            suggested_qty = max(10, round(avg_daily_sales * 30 - item["stock"]))
            restock_suggestions.append({
                "product_id": item["product_id"],
                "product_name": item["product_name"],
                "current_stock": item["stock"],
                "avg_daily_sales": round(avg_daily_sales, 1),
                "suggested_qty": suggested_qty,
                "reason": "库存不足" if item["stock"] < 10 else "销量快，需补货",
            })

    return (
        jsonify(
            {
                "shop": shop.to_dict(),
                "summary": {
                    "total_products": total_products,
                    "total_orders": total_orders,
                    "total_revenue": round(total_revenue, 2),
                    "avg_order_value": round(total_revenue / total_orders, 2) if total_orders > 0 else 0,
                },
                "product_sales": [
                    {
                        "product": product.to_dict(),
                        "total_sales": int(total_sales),
                        "total_revenue": float(total_revenue) if total_revenue else 0,
                    }
                    for product, total_sales, total_revenue in product_sales
                ],
                "low_stock_products": [product.to_dict() for product in low_stock_products[:5]],
                "daily_sales": [
                    {
                        "date": str(row[0]),
                        "amount": float(row[2]) if row[2] else 0,
                    }
                    for row in daily_sales
                ],
                "inventory_turnover": inventory_turnover,
                "restock_suggestions": restock_suggestions,
            }
        ),
        200,
    )


@analytics_bp.route("/seller/sales/trend", methods=["GET"])
@jwt_required()
def seller_sales_trend():
    """卖家销售趋势分析"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return jsonify({"error": "无权访问"}), 403

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        return jsonify({"error": "您还没有店铺"}), 404

    days = request.args.get("days", 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    group_by = request.args.get("group_by", "day")  # day, week, month

    product_ids_subquery = db.session.query(Product.id).filter_by(shop_id=shop.id)

    if group_by == "week":
        # 按周分组
        period_expr = week_bucket(Order.created_at)
        sales_trend = (
            db.session.query(
                period_expr.label("period"),
                func.count(Order.id).label("order_count"),
                func.sum(OrderItem.subtotal).label("revenue"),
            )
            .join(OrderItem, Order.id == OrderItem.order_id)
            .filter(OrderItem.product_id.in_(product_ids_subquery), Order.created_at >= start_date)
            .group_by(period_expr)
            .order_by(period_expr)
            .all()
        )
        result = [
            {
                "period": str(row[0]),
                "order_count": row[1],
                "revenue": float(row[2]) if row[2] else 0,
            }
            for row in sales_trend
        ]
    else:
        # 按天分组
        sales_trend = (
            db.session.query(
                date_bucket(Order.created_at).label("date"),
                func.count(Order.id).label("order_count"),
                func.sum(OrderItem.subtotal).label("revenue"),
            )
            .join(OrderItem, Order.id == OrderItem.order_id)
            .filter(OrderItem.product_id.in_(product_ids_subquery), Order.created_at >= start_date)
            .group_by(date_bucket(Order.created_at))
            .order_by("date")
            .all()
        )
        result = [
            {
                "date": str(row[0]),
                "order_count": row[1],
                "revenue": float(row[2]) if row[2] else 0,
            }
            for row in sales_trend
        ]

    return jsonify({"sales_trend": result}), 200


@analytics_bp.route("/seller/products/performance", methods=["GET"])
@jwt_required()
def seller_product_performance():
    """卖家商品绩效分析"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return jsonify({"error": "无权访问"}), 403

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        return jsonify({"error": "您还没有店铺"}), 404

    days = request.args.get("days", 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)

    # 获取店铺所有商品的销售表现
    shop_products = db.session.query(Product.id).filter_by(shop_id=shop.id).subquery()
    
    sales_data = (
        db.session.query(
            OrderItem.product_id,
            func.sum(OrderItem.quantity).label("total_sales"),
            func.sum(OrderItem.subtotal).label("total_revenue"),
        )
        .outerjoin(Order, OrderItem.order_id == Order.id)
        .filter(OrderItem.product_id.in_(shop_products), (Order.created_at >= start_date) | (Order.id.is_(None)))
        .group_by(OrderItem.product_id)
        .subquery()
    )
    
    product_performance = (
        db.session.query(
            Product,
            func.coalesce(sales_data.c.total_sales, 0).label("total_sales"),
            func.coalesce(sales_data.c.total_revenue, 0).label("total_revenue"),
        )
        .outerjoin(sales_data, Product.id == sales_data.c.product_id)
        .filter(Product.shop_id == shop.id)
        .order_by(desc(sales_data.c.total_revenue))
        .all()
    )

    # 计算毛利
    performance_data = []
    for product, total_sales, total_revenue in product_performance:
        total_sales = int(total_sales) if total_sales else 0
        total_revenue = float(total_revenue) if total_revenue else 0
        
        # 计算毛利
        cost = product.cost or 0
        gross_profit = total_revenue - (cost * total_sales)
        gross_margin = (gross_profit / total_revenue * 100) if total_revenue > 0 else 0
        
        # 计算转化率（浏览到购买）
        view_count = UserBehavior.query.filter(
            UserBehavior.product_id == product.id,
            UserBehavior.behavior_type == 'view'
        ).count()
        conversion_rate = (total_sales / view_count * 100) if view_count > 0 and total_sales > 0 else 0

        performance_data.append({
            "product": product.to_dict(),
            "total_sales": total_sales,
            "total_revenue": round(total_revenue, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_margin": round(gross_margin, 2),
            "conversion_rate": round(conversion_rate, 2),
            "view_count": view_count,
        })

    return jsonify({"product_performance": performance_data}), 200


@analytics_bp.route("/user/profile", methods=["GET"])
@jwt_required()
def user_analytics():
    """买家数据分析"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.BUYER:
        return jsonify({"error": "无权访问"}), 403

    orders = Order.query.filter_by(buyer_id=current_user_id).all()
    total_spent = sum(
        order.total_amount for order in orders if order.status in ["paid", "shipped", "completed"]
    )
    total_orders = len(orders)

    # 品类偏好
    category_preference = (
        db.session.query(
            Category.id,
            Category.name,
            func.count(OrderItem.id).label("purchase_count"),
            func.sum(OrderItem.subtotal).label("total_spent"),
        )
        .join(Product, Category.id == Product.category_id)
        .join(OrderItem, Product.id == OrderItem.product_id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.buyer_id == current_user_id, Order.status == "completed")
        .group_by(Category.id, Category.name)
        .order_by(func.count(OrderItem.id).desc())
        .limit(5)
        .all()
    )

    # 最近浏览记录
    recent_views = (
        db.session.query(UserBehavior, Product)
        .join(Product, UserBehavior.product_id == Product.id)
        .filter(UserBehavior.user_id == current_user_id, UserBehavior.behavior_type == "view")
        .order_by(UserBehavior.created_at.desc())
        .limit(10)
        .all()
    )

    # 购买频率分析
    completed_orders = Order.query.filter_by(buyer_id=current_user_id, status="completed").all()
    if completed_orders:
        first_purchase = min(o.created_at for o in completed_orders)
        last_purchase = max(o.created_at for o in completed_orders)
        days_since_first = (datetime.utcnow() - first_purchase).days or 1
        avg_days_between_orders = round(days_since_first / len(completed_orders), 1)
    else:
        avg_days_between_orders = 0

    # 购物时间偏好：按小时聚合。
    # 在 Python 侧统计，避免 DATEPART 这类 SQL Server 专用函数，SQLite / SQL Server 都能跑。
    from collections import Counter

    hour_counter = Counter(
        order.created_at.hour
        for order in Order.query.filter_by(buyer_id=current_user_id).all()
        if order.created_at
    )
    time_preference = sorted(hour_counter.items())

    return (
        jsonify(
            {
                "summary": {
                    "total_orders": total_orders,
                    "total_spent": round(total_spent, 2),
                    "avg_order_value": round(total_spent / total_orders, 2) if total_orders > 0 else 0,
                    "avg_days_between_orders": avg_days_between_orders,
                },
                "category_preference": [
                    {
                        "category_id": cat_id,
                        "category_name": cat_name,
                        "purchase_count": purchase_count,
                        "total_spent": round(float(total_spent) if total_spent else 0, 2),
                    }
                    for cat_id, cat_name, purchase_count, total_spent in category_preference
                ],
                "recent_views": [
                    {"product": product.to_dict(), "viewed_at": behavior.created_at.isoformat()}
                    for behavior, product in recent_views
                ],
                "time_preference": [
                    {"hour": int(hour), "order_count": count}
                    for hour, count in time_preference
                ],
            }
        ),
        200,
    )


@analytics_bp.route("/market/trending", methods=["GET"])
@jwt_required()
def market_trending():
    """市场趋势分析 - 热门商品和品类"""
    days = request.args.get("days", 7, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)

    # 热销商品排行
    trending_sales = (
        db.session.query(
            OrderItem.product_id,
            func.sum(OrderItem.quantity).label("total_sales"),
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.created_at >= start_date)
        .group_by(OrderItem.product_id)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(10)
        .subquery()
    )
    trending_products = (
        db.session.query(
            Product,
            trending_sales.c.total_sales,
        )
        .join(trending_sales, Product.id == trending_sales.c.product_id)
        .filter(Product.status == "active")
        .all()
    )

    # 热门品类
    trending_categories = (
        db.session.query(
            Category.id,
            Category.name,
            func.sum(OrderItem.quantity).label("total_sales"),
            func.count(Product.id).label("product_count"),
        )
        .join(Product, Category.id == Product.category_id)
        .join(OrderItem, Product.id == OrderItem.product_id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.created_at >= start_date, Product.status == "active")
        .group_by(Category.id, Category.name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
        .all()
    )

    # 新品上架趋势
    new_products = (
        db.session.query(
            date_bucket(Product.created_at).label("date"),
            func.count(Product.id).label("count"),
        )
        .filter(Product.created_at >= start_date, Product.status == "active")
        .group_by(date_bucket(Product.created_at))
        .order_by("date")
        .all()
    )

    return jsonify({
        "trending_products": [
            {
                "product": product.to_dict(),
                "total_sales": int(total_sales),
            }
            for product, total_sales in trending_products
        ],
        "trending_categories": [
            {
                "category_id": cat_id,
                "category_name": cat_name,
                "total_sales": int(total_sales),
                "product_count": product_count,
            }
            for cat_id, cat_name, total_sales, product_count in trending_categories
        ],
        "new_product_trend": [
            {"date": str(row[0]), "count": row[1]}
            for row in new_products
        ],
    }), 200


@analytics_bp.route("/seller/product/sales", methods=["GET"])
@jwt_required()
def seller_product_sales():
    """获取单个商品的销售数据（用于图表展示）"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return jsonify({"error": "无权访问"}), 403

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        return jsonify({"error": "您还没有店铺"}), 404

    product_id = request.args.get("product_id", type=int)
    days = request.args.get("days", 30, type=int)
    
    if not product_id:
        return jsonify({"error": "请提供商品ID"}), 400

    product = Product.query.get(product_id)
    if not product or product.shop_id != shop.id:
        return jsonify({"error": "商品不存在"}), 404

    start_date = datetime.utcnow() - timedelta(days=days)

    # 获取商品的销售历史数据（按天分组）
    sales_history = (
        db.session.query(
            date_bucket(Order.created_at).label("date"),
            func.sum(OrderItem.quantity).label("quantity"),
            func.sum(OrderItem.subtotal).label("revenue"),
        )
        .join(OrderItem, Order.id == OrderItem.order_id)
        .filter(OrderItem.product_id == product_id, Order.created_at >= start_date)
        .group_by(date_bucket(Order.created_at))
        .order_by("date")
        .all()
    )

    # 获取商品的浏览数据
    view_history = (
        db.session.query(
            date_bucket(UserBehavior.created_at).label("date"),
            func.count(UserBehavior.id).label("view_count"),
        )
        .filter(UserBehavior.product_id == product_id, UserBehavior.created_at >= start_date)
        .group_by(date_bucket(UserBehavior.created_at))
        .order_by("date")
        .all()
    )

    # 获取商品评价数据
    reviews = Review.query.filter(Review.product_id == product_id).all()
    avg_rating = sum(r.rating for r in reviews) / len(reviews) if reviews else 0

    # 合并销售和浏览数据
    sales_dict = {str(row[0]): {"quantity": row[1], "revenue": float(row[2]) if row[2] else 0} for row in sales_history}
    view_dict = {str(row[0]): row[1] for row in view_history}

    # 生成完整日期范围的数据
    result = []
    for i in range(days):
        date = (datetime.utcnow() - timedelta(days=days - i - 1)).strftime("%Y-%m-%d")
        result.append({
            "date": date,
            "sales_quantity": sales_dict.get(date, {}).get("quantity", 0) or 0,
            "sales_revenue": sales_dict.get(date, {}).get("revenue", 0),
            "view_count": view_dict.get(date, 0) or 0,
        })

    total_sales = sum(row[1] for row in sales_history)
    total_revenue = sum(float(row[2]) if row[2] else 0 for row in sales_history)
    total_views = sum(row[1] for row in view_history)

    return jsonify({
        "product": product.to_dict(),
        "sales_data": result,
        "summary": {
            "total_sales": total_sales,
            "total_revenue": round(total_revenue, 2),
            "total_views": total_views,
            "avg_rating": round(avg_rating, 2),
            "review_count": len(reviews),
            "current_stock": product.stock,
        },
    }), 200


@analytics_bp.route("/predict/sales", methods=["POST"])
@jwt_required()
def predict_sales():
    """销售预测 - 基于历史数据预测未来销量"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return jsonify({"error": "无权访问"}), 403

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        return jsonify({"error": "您还没有店铺"}), 404

    data = request.get_json()
    product_id = data.get("product_id")
    days = data.get("days", 7)

    if not product_id:
        return jsonify({"error": "请提供商品ID"}), 400

    product = Product.query.get(product_id)
    if not product or product.shop_id != shop.id:
        return jsonify({"error": "商品不存在"}), 404

    # 获取历史销售数据
    start_date = datetime.utcnow() - timedelta(days=30)
    historical_sales = (
        db.session.query(
            date_bucket(Order.created_at).label("date"),
            func.sum(OrderItem.quantity).label("quantity"),
        )
        .join(OrderItem, Order.id == OrderItem.order_id)
        .filter(OrderItem.product_id == product_id, Order.created_at >= start_date)
        .group_by(date_bucket(Order.created_at))
        .order_by("date")
        .all()
    )

    if not historical_sales:
        return jsonify({
            "product_id": product_id,
            "product_name": product.name,
            "prediction": [],
            "message": "历史数据不足，无法预测",
        })

    # 计算日均销量
    total_quantity = sum(row[1] for row in historical_sales)
    avg_daily = total_quantity / len(historical_sales)

    # 生成预测数据（简单预测：基于日均销量）
    prediction = []
    for i in range(1, days + 1):
        predict_date = datetime.utcnow() + timedelta(days=i)
        prediction.append({
            "date": predict_date.strftime("%Y-%m-%d"),
            "predicted_sales": round(avg_daily, 1),
            "confidence": min(90, len(historical_sales) * 3),  # 基于数据量的置信度
        })

    return jsonify({
        "product_id": product_id,
        "product_name": product.name,
        "current_stock": product.stock,
        "avg_daily_sales": round(avg_daily, 1),
        "prediction": prediction,
        "suggested_restock": max(0, round(avg_daily * days) - product.stock),
    }), 200