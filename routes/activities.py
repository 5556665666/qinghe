"""店铺活动与公告路由

买家端：
  GET  /api/activities            活动 / 公告列表
  GET  /api/activities/banners    首页横幅与公告栏数据
  GET  /api/activities/<id>       活动详情

卖家端：
  GET    /api/seller/activities
  POST   /api/seller/activities
  PUT    /api/seller/activities/<id>
  DELETE /api/seller/activities/<id>
  POST   /api/seller/activities/<id>/status
"""
import json
from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import Activity, Product, Shop, User, UserRole, db

activity_bp = Blueprint("activity", __name__)
seller_activity_bp = Blueprint("seller_activity", __name__)

ACTIVITY_TYPES = ("limited_price", "full_reduction", "notice")


def _parse_dt(value):
    """兼容前端传 'YYYY-MM-DD HH:mm' / ISO 字符串。"""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


def _require_seller():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return None, None, (jsonify({"error": "无权访问"}), 403)

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        return None, None, (jsonify({"error": "您还没有店铺"}), 404)
    return user, shop, None


def _clear_product_promo(product_ids):
    """把商品上的限时价清空（活动下线 / 换品时调用）。"""
    if not product_ids:
        return
    products = Product.query.filter(Product.id.in_(product_ids)).all()
    for product in products:
        product.activity_price = None
        product.activity_start_at = None
        product.activity_end_at = None


def _apply_limited_price(shop, activity, items):
    """把限时特价商品的促销价写入 Product，供下单与列表统一读取。"""
    old_ids = [
        item.get("product_id")
        for item in (json.loads(activity.products_json) if activity.products_json else [])
    ]
    new_ids = [item["product_id"] for item in items]

    # 本次不再参与活动的商品，清空其活动价
    _clear_product_promo([pid for pid in old_ids if pid not in new_ids])

    cleaned = []
    for item in items:
        product = Product.query.get(item["product_id"])
        if not product or product.shop_id != shop.id:
            return "活动商品不存在或不属于当前店铺"

        promo_price = float(item.get("promo_price") or 0)
        if promo_price <= 0:
            return "活动价必须大于 0"

        product.activity_price = promo_price
        product.activity_start_at = activity.start_at
        product.activity_end_at = activity.end_at
        cleaned.append({"product_id": product.id, "promo_price": promo_price})

    activity.products_json = json.dumps(cleaned, ensure_ascii=False)
    return None


# ---------------------------------------------------------------------------
# 买家端
# ---------------------------------------------------------------------------

@activity_bp.route("/", methods=["GET"], strict_slashes=False)
def list_activities():
    """活动列表。默认只返回运行中的活动，卖家端走 /api/seller/activities。"""
    activity_type = request.args.get("type")
    include_all = request.args.get("all") == "1"

    query = Activity.query
    if activity_type:
        query = query.filter(Activity.activity_type == activity_type)

    activities = query.order_by(Activity.is_pinned.desc(), Activity.created_at.desc()).all()
    rows = [item.to_dict() for item in activities]
    if not include_all:
        rows = [row for row in rows if row["is_running"]]
    return jsonify({"activities": rows, "total": len(rows)}), 200


@activity_bp.route("/banners", methods=["GET"])
def activity_banners():
    """首页用：进行中的活动横幅 + 公告栏。"""
    now = datetime.utcnow()
    activities = (
        Activity.query.filter(Activity.status == "active")
        .order_by(Activity.is_pinned.desc(), Activity.created_at.desc())
        .all()
    )
    running = [item for item in activities if item.is_running(now)]

    promotions = [
        item.to_dict() for item in running
        if item.activity_type in ("limited_price", "full_reduction")
    ]
    notices = [
        item.to_dict() for item in running
        if item.activity_type == "notice"
    ]
    return jsonify({"promotions": promotions, "notices": notices}), 200


@activity_bp.route("/<int:activity_id>", methods=["GET"])
def activity_detail(activity_id):
    activity = Activity.query.get(activity_id)
    if not activity:
        return jsonify({"error": "活动不存在"}), 404

    data = activity.to_dict()
    data["products"] = []
    for item in (json.loads(activity.products_json) if activity.products_json else []):
        product = Product.query.get(item.get("product_id"))
        if not product:
            continue
        data["products"].append({
            "product": product.to_dict(),
            "promo_price": item.get("promo_price"),
        })
    return jsonify({"activity": data}), 200


# ---------------------------------------------------------------------------
# 卖家端
# ---------------------------------------------------------------------------

@seller_activity_bp.route("/", methods=["GET"], strict_slashes=False)
@jwt_required()
def seller_list_activities():
    _, shop, error = _require_seller()
    if error:
        return error

    activity_type = request.args.get("type")
    query = Activity.query.filter_by(shop_id=shop.id)
    if activity_type:
        query = query.filter(Activity.activity_type == activity_type)

    activities = query.order_by(Activity.created_at.desc()).all()
    return jsonify({"activities": [item.to_dict() for item in activities],
                    "total": len(activities)}), 200


def _build_activity_payload(activity, data):
    """把请求体写进活动对象，返回错误信息或 None。"""
    title = (data.get("title") or "").strip()
    if not title:
        return "请填写活动标题"

    activity_type = data.get("activity_type") or "notice"
    if activity_type not in ACTIVITY_TYPES:
        return "活动类型不合法"

    activity.title = title
    activity.subtitle = (data.get("subtitle") or "").strip() or None
    activity.cover_image = (data.get("cover_image") or "").strip() or None
    activity.activity_type = activity_type
    activity.description = (data.get("description") or "").strip() or None
    activity.start_at = _parse_dt(data.get("start_at")) or datetime.utcnow()
    activity.end_at = _parse_dt(data.get("end_at"))
    activity.is_pinned = bool(data.get("is_pinned"))

    if activity_type == "full_reduction":
        threshold = float(data.get("threshold_amount") or 0)
        reduce = float(data.get("reduce_amount") or 0)
        if threshold <= 0 or reduce <= 0:
            return "满减活动需要填写满多少减多少，且必须大于 0"
        if reduce >= threshold:
            return "减免金额必须小于门槛金额"
        activity.threshold_amount = threshold
        activity.reduce_amount = reduce
    else:
        activity.threshold_amount = 0
        activity.reduce_amount = 0

    return None


@seller_activity_bp.route("/", methods=["POST"], strict_slashes=False)
@jwt_required()
def seller_create_activity():
    _, shop, error = _require_seller()
    if error:
        return error

    data = request.get_json() or {}
    activity = Activity(shop_id=shop.id, status="active")
    message = _build_activity_payload(activity, data)
    if message:
        return jsonify({"error": message}), 400

    if activity.activity_type == "limited_price":
        if not activity.end_at:
            return jsonify({"error": "限时特价必须设置结束时间"}), 400
        items = data.get("products") or []
        if not items:
            return jsonify({"error": "请选择参与限时特价的商品"}), 400

    db.session.add(activity)
    db.session.flush()

    if activity.activity_type == "limited_price":
        message = _apply_limited_price(shop, activity, data.get("products") or [])
        if message:
            db.session.rollback()
            return jsonify({"error": message}), 400

    db.session.commit()
    return jsonify({"message": "活动已发布", "activity": activity.to_dict()}), 201


@seller_activity_bp.route("/<int:activity_id>", methods=["PUT"])
@jwt_required()
def seller_update_activity(activity_id):
    _, shop, error = _require_seller()
    if error:
        return error

    activity = Activity.query.filter_by(id=activity_id, shop_id=shop.id).first()
    if not activity:
        return jsonify({"error": "活动不存在"}), 404

    data = request.get_json() or {}
    message = _build_activity_payload(activity, data)
    if message:
        return jsonify({"error": message}), 400

    if activity.activity_type == "limited_price":
        message = _apply_limited_price(shop, activity, data.get("products") or [])
        if message:
            db.session.rollback()
            return jsonify({"error": message}), 400
    else:
        # 类型不再是限时特价时，清空原商品的活动价
        old_ids = [
            item.get("product_id")
            for item in (json.loads(activity.products_json) if activity.products_json else [])
        ]
        _clear_product_promo(old_ids)
        activity.products_json = None

    db.session.commit()
    return jsonify({"message": "活动已更新", "activity": activity.to_dict()}), 200


@seller_activity_bp.route("/<int:activity_id>", methods=["DELETE"])
@jwt_required()
def seller_delete_activity(activity_id):
    _, shop, error = _require_seller()
    if error:
        return error

    activity = Activity.query.filter_by(id=activity_id, shop_id=shop.id).first()
    if not activity:
        return jsonify({"error": "活动不存在"}), 404

    old_ids = [
        item.get("product_id")
        for item in (json.loads(activity.products_json) if activity.products_json else [])
    ]
    _clear_product_promo(old_ids)
    db.session.delete(activity)
    db.session.commit()
    return jsonify({"message": "活动已删除"}), 200


@seller_activity_bp.route("/<int:activity_id>/status", methods=["POST"])
@jwt_required()
def seller_toggle_activity(activity_id):
    _, shop, error = _require_seller()
    if error:
        return error

    activity = Activity.query.filter_by(id=activity_id, shop_id=shop.id).first()
    if not activity:
        return jsonify({"error": "活动不存在"}), 404

    data = request.get_json() or {}
    status = data.get("status")
    if status not in ("active", "offline"):
        return jsonify({"error": "状态不合法"}), 400

    activity.status = status
    # 下线时同步收回商品活动价，恢复日常价
    if status == "offline":
        old_ids = [
            item.get("product_id")
            for item in (json.loads(activity.products_json) if activity.products_json else [])
        ]
        _clear_product_promo(old_ids)
    elif activity.activity_type == "limited_price" and activity.products_json:
        for item in json.loads(activity.products_json):
            product = Product.query.get(item.get("product_id"))
            if product:
                product.activity_price = item.get("promo_price")
                product.activity_start_at = activity.start_at
                product.activity_end_at = activity.end_at

    db.session.commit()
    return jsonify({"message": "状态已更新", "activity": activity.to_dict()}), 200
