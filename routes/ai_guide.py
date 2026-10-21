"""AI 导购路由

买家用自己的话描述需求（预算、用途、品质要求等），AI 会**自己调用工具**去查真实数据
（分类、商品检索、买家评价原文），再给出回答与推荐；后端把 AI 实际检索到的商品查出来，
连同「AI 的回答 + 实际生效的筛选条件 + 商品列表」一起返回。

个性化：登录买家的历史偏好（已购品类、浏览/收藏品类、常购价位）会作为上下文注入，
让推荐「认识人」，而不是所有人问同一个问题都得到同一个答案。
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import func, or_

import ai_service
import ai_tools
from models import Category, Favorite, Order, OrderItem, Product, UserBehavior, db

ai_guide_bp = Blueprint("ai_guide", __name__)

MAX_MESSAGES = 12       # 最多回传给模型的历史消息条数
MAX_CONTENT_LEN = 1500  # 单条消息截断长度
CATALOG_LIMIT = 200     # 本地规则兜底时读取的商品数量上限
RESULT_LIMIT = 24       # 返回给前端的筛选结果数量上限
SORT_FIELDS = {"sales", "price", "rating", "created_at", "review_count"}
PAID_STATUSES = ("paid", "shipped", "completed", "delivered")


def _compact(product):
    """本地规则兜底时用的商品紧凑字段。"""
    return {
        "id": product.id,
        "name": product.name,
        "category_id": product.category_id,
        "category_name": product.category.name if product.category else "",
        "price": product.price,
        "original_price": product.original_price,
        "rating": product.rating,
        "review_count": product.review_count,
        "sales": product.sales,
        "stock": product.stock,
        "tags": product.tags.split(",") if product.tags else [],
    }


def _category_names():
    return {item.id: item.name for item in Category.query.all()}


def _build_profile_text(user_id):
    """把买家的历史行为压缩成一段偏好摘要，注入导购上下文实现个性化。

    人均行为数据量不大（几条到几十条），所以直接聚合统计，不额外维护画像表。
    """
    names = _category_names()

    bought = (
        db.session.query(Product.category_id, func.count(OrderItem.id))
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.buyer_id == user_id, Order.status.in_(PAID_STATUSES))
        .group_by(Product.category_id)
        .all()
    )

    viewed = (
        db.session.query(Product.category_id, func.count(UserBehavior.id))
        .join(Product, Product.id == UserBehavior.product_id)
        .filter(UserBehavior.user_id == user_id)
        .group_by(Product.category_id)
        .order_by(func.count(UserBehavior.id).desc())
        .limit(5)
        .all()
    )

    favorites = (
        db.session.query(Product.name)
        .join(Favorite, Favorite.product_id == Product.id)
        .filter(Favorite.user_id == user_id)
        .limit(5)
        .all()
    )

    avg_price = (
        db.session.query(func.avg(OrderItem.price))
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.buyer_id == user_id, Order.status.in_(PAID_STATUSES))
        .scalar()
    )

    lines = []
    if bought:
        detail = "、".join(f"{names.get(cid) or '其他'} {count} 件" for cid, count in bought[:5])
        lines.append(f"已购品类：{detail}")
    if avg_price:
        lines.append(f"平均购买单价：¥{round(float(avg_price), 2)}")
    if viewed:
        detail = "、".join(f"{names.get(cid) or '其他'} {count} 次" for cid, count in viewed)
        lines.append(f"近期浏览/收藏品类：{detail}")
    if favorites:
        lines.append("收藏过的商品：" + "、".join(name for (name,) in favorites))

    if not lines:
        return None

    return (
        "买家历史偏好（来自该账号的真实行为数据，用于个性化推荐）：\n"
        + "\n".join(lines)
        + "\n请优先考虑符合其偏好的品类与价位，但买家本次的明确要求优先于历史偏好。"
    )


def _run_query(criteria, use_keyword=True, use_rating=True):
    """按给定条件查商品；use_keyword / use_rating 控制这两个条件是否参与筛选。"""
    query = Product.query.filter_by(status="active")

    keyword = criteria.get("keyword")
    if use_keyword and keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                Product.name.like(like),
                Product.description.like(like),
                Product.tags.like(like),
            )
        )
    if criteria.get("category_id"):
        query = query.filter_by(category_id=criteria["category_id"])
    if criteria.get("min_price") is not None:
        query = query.filter(Product.price >= criteria["min_price"])
    if criteria.get("max_price") is not None:
        query = query.filter(Product.price <= criteria["max_price"])
    if use_rating and criteria.get("min_rating") is not None:
        query = query.filter(Product.rating >= criteria["min_rating"])

    # 排序字段再用白名单兜一次，避免非法字段被当成 getattr 参数
    sort_by = criteria.get("sort_by") if criteria.get("sort_by") in SORT_FIELDS else "sales"
    field = getattr(Product, sort_by)
    query = query.order_by(field.asc() if criteria.get("order") == "asc" else field.desc())

    return query.limit(RESULT_LIMIT).all()


def _relaxed_products(criteria):
    """条件过严时的备选查询：依次放开关键词、最低评分，价格与分类仍然保留。"""
    for use_keyword, use_rating in ((False, True), (False, False)):
        products = _run_query(criteria, use_keyword, use_rating)
        if products:
            applied = dict(criteria)
            if not use_keyword:
                applied.pop("keyword", None)
            if not use_rating:
                applied.pop("min_rating", None)
            return products, applied
    return [], dict(criteria)


def _fetch_picked(ids):
    """按 AI 的推荐顺序取出被点名的商品，保证回答与商品列表一致。"""
    if not ids:
        return []
    products = Product.query.filter(Product.id.in_(ids), Product.status == "active").all()
    by_id = {product.id: product for product in products}
    return [by_id[item] for item in ids if item in by_id]


@ai_guide_bp.route("/guide", methods=["POST"])
@jwt_required()
def ai_guide():
    """AI 导购：接收多轮对话，返回回答 + 筛选条件 + 筛选结果。"""
    user_id = int(get_jwt_identity())
    data = request.get_json() or {}
    raw_messages = data.get("messages")
    if not isinstance(raw_messages, list):
        return jsonify({"error": "messages 必须是数组"}), 400

    messages = []
    for item in raw_messages[-MAX_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content[:MAX_CONTENT_LEN]})

    if not messages or messages[-1]["role"] != "user":
        return jsonify({"error": "请先输入你的购物需求"}), 400

    # 本地规则兜底需要一份商品清单在内存里做筛选。
    # 无论 AI 是否启用都预先取好：AI 调用失败时也会降级到这条路，缺了它会直接 500。
    catalog = [
        _compact(product)
        for product in Product.query.filter_by(status="active")
        .order_by(Product.sales.desc())
        .limit(CATALOG_LIMIT)
        .all()
    ]

    result = ai_service.guide(
        messages,
        tools=ai_tools.TOOL_SCHEMAS,
        tool_executor=ai_tools.execute,
        profile_text=_build_profile_text(user_id),
        catalog=catalog,
    )

    # 筛选用「AI 最后一次实际检索的条件」，保证前端展示的标签与真实查询一致
    criteria = result.get("criteria") or {}
    products = _run_query(criteria)
    applied = dict(criteria)

    # AI 点名推荐的商品优先展示，保证「嘴上推荐的商品」一定出现在列表里。
    # 严格条件筛不出商品时，只有在 AI 给出了替代推荐的前提下才放宽条件补货，
    # 否则（AI 已如实说明无货）保持空列表，避免为了凑数而和回答自相矛盾。
    picks = result.get("picks") or []
    picked = _fetch_picked([item["product_id"] for item in picks])
    if not products and picked:
        products, applied = _relaxed_products(criteria)

    picked_ids = {product.id for product in picked}
    merged = (picked + [product for product in products if product.id not in picked_ids])[:RESULT_LIMIT]

    result["criteria"] = applied
    result["products"] = [product.to_dict() for product in merged]
    result["total"] = len(merged)
    return jsonify(result), 200
