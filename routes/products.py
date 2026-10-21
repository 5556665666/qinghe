"""Product routes."""
import json

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required, verify_jwt_in_request
from sqlalchemy import or_

from models import Category, Product, Shop, User, UserRole, db
from recommender import recommender

products_bp = Blueprint("products", __name__)


def _normalize_tags(raw_tags):
    if not raw_tags:
        return ""
    if isinstance(raw_tags, str):
        tags = raw_tags.replace("，", ",").split(",")
    else:
        tags = raw_tags
    cleaned = [str(tag).strip() for tag in tags if str(tag).strip()]
    return ",".join(cleaned)


def _normalize_images(raw_images):
    if not raw_images:
        return "[]"
    if isinstance(raw_images, str):
        return raw_images
    return json.dumps(raw_images)


def _can_view_all_status(shop_id=None):
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return False

    current_user_id = get_jwt_identity()
    if not current_user_id:
        return False

    user = User.query.get(int(current_user_id))
    if not user:
        return False
    if user.role == UserRole.ADMIN:
        return True
    if user.role != UserRole.SELLER or not shop_id:
        return False

    shop = Shop.query.filter_by(owner_id=user.id).first()
    return bool(shop and shop.id == shop_id)


@products_bp.route("/", methods=["GET"], strict_slashes=False)
def list_products():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    category_id = request.args.get("category_id", type=int)
    shop_id = request.args.get("shop_id", type=int)
    keyword = (request.args.get("keyword") or "").strip()
    min_price = request.args.get("min_price", type=float)
    max_price = request.args.get("max_price", type=float)
    sort_by = request.args.get("sort_by", "created_at")
    order = request.args.get("order", "desc")
    status = request.args.get("status", "active")

    query = Product.query

    if status == "all":
        if not _can_view_all_status(shop_id=shop_id):
            query = query.filter_by(status="active")
    elif status and status != "active":
        if _can_view_all_status(shop_id=shop_id):
            query = query.filter_by(status=status)
        else:
            query = query.filter_by(status="active")
    else:
        query = query.filter_by(status="active")

    if category_id:
        query = query.filter_by(category_id=category_id)
    if shop_id:
        query = query.filter_by(shop_id=shop_id)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            or_(
                Product.name.like(like),
                Product.description.like(like),
                Product.tags.like(like),
            )
        )
    if min_price is not None:
        query = query.filter(Product.price >= min_price)
    if max_price is not None:
        query = query.filter(Product.price <= max_price)

    sort_field = getattr(Product, sort_by, Product.created_at)
    query = query.order_by(sort_field.asc() if order == "asc" else sort_field.desc())

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return (
        jsonify(
            {
                "products": [product.to_dict() for product in pagination.items],
                "total": pagination.total,
                "page": page,
                "per_page": per_page,
                "pages": pagination.pages,
            }
        ),
        200,
    )


@products_bp.route("/<int:product_id>", methods=["GET"])
def get_product(product_id):
    product = Product.query.get(product_id)
    if not product or product.status != "active":
        return jsonify({"error": "商品不存在"}), 404

    try:
        verify_jwt_in_request(optional=True)
        current_user_id = get_jwt_identity()
        if current_user_id:
            recommender.record_behavior(int(current_user_id), product_id, "view")
    except Exception:
        pass

    similar_products = recommender.get_similar_products(product_id, limit=5)
    return (
        jsonify(
            {
                "product": product.to_dict(),
                "similar_products": [item.to_dict() for item in similar_products],
            }
        ),
        200,
    )


@products_bp.route("/", methods=["POST"], strict_slashes=False)
@jwt_required()
def create_product():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.SELLER:
        return jsonify({"error": "只有卖家可以发布商品"}), 403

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
        db.session.flush()

    data = request.get_json() or {}
    for field in ["name", "price", "category_id"]:
        if data.get(field) in [None, ""]:
            return jsonify({"error": f"{field} is required"}), 400

    category = Category.query.get(data["category_id"])
    if not category:
        return jsonify({"error": "商品分类不存在"}), 400

    product = Product(
        shop_id=shop.id,
        category_id=data["category_id"],
        name=data["name"].strip(),
        description=(data.get("description") or "").strip(),
        price=data["price"],
        original_price=data.get("original_price"),
        cost=data.get("cost"),
        stock=data.get("stock", 0),
        images=_normalize_images(data.get("images")),
        tags=_normalize_tags(data.get("tags")),
        status=data.get("status", "active"),
    )

    db.session.add(product)
    db.session.commit()
    return jsonify({"message": "商品发布成功", "product": product.to_dict()}), 201


@products_bp.route("/<int:product_id>", methods=["PUT"])
@jwt_required()
def update_product(product_id):
    current_user_id = int(get_jwt_identity())
    product = Product.query.get(product_id)
    if not product:
        return jsonify({"error": "商品不存在"}), 404

    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop or product.shop_id != shop.id:
        return jsonify({"error": "无权修改此商品"}), 403

    data = request.get_json() or {}

    if "category_id" in data:
        category = Category.query.get(data["category_id"])
        if not category:
            return jsonify({"error": "商品分类不存在"}), 400
        product.category_id = data["category_id"]

    for field in ["name", "description", "price", "original_price", "cost", "stock", "status"]:
        if field in data:
            setattr(product, field, data[field])

    if "images" in data:
        product.images = _normalize_images(data["images"])
    if "tags" in data:
        product.tags = _normalize_tags(data["tags"])

    db.session.commit()
    return jsonify({"message": "商品更新成功", "product": product.to_dict()}), 200


@products_bp.route("/hot", methods=["GET"])
def get_hot_products():
    """获取热门商品 - 按销量排序取前10"""
    limit = request.args.get("limit", 10, type=int)
    products = Product.query.filter_by(status="active") \
        .order_by(Product.sales.desc()) \
        .limit(limit) \
        .all()
    return jsonify({"products": [product.to_dict() for product in products]}), 200


@products_bp.route("/<int:product_id>", methods=["DELETE"])
@jwt_required()
def delete_product(product_id):
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    product = Product.query.get(product_id)
    if not product:
        return jsonify({"error": "商品不存在"}), 404

    # 管理员可以删除任意商品
    if user.role == UserRole.ADMIN:
        product.status = "deleted"
        db.session.commit()
        return jsonify({"message": "商品已下架"}), 200

    # 卖家只能删除自己店铺的商品
    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop or product.shop_id != shop.id:
        return jsonify({"error": "无权删除此商品"}), 403

    product.status = "deleted"
    db.session.commit()
    return jsonify({"message": "商品删除成功"}), 200


@products_bp.route("/admin/list", methods=["GET"])
@jwt_required()
def admin_list_products():
    """管理员查看所有商品（包括已下架）"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.ADMIN:
        return jsonify({"error": "无权访问"}), 403

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    keyword = (request.args.get("keyword") or "").strip()
    status = request.args.get("status")

    query = Product.query

    if keyword:
        query = query.filter(Product.name.like(f"%{keyword}%"))
    if status:
        query = query.filter_by(status=status)

    query = query.order_by(Product.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return (
        jsonify(
            {
                "products": [product.to_dict() for product in pagination.items],
                "total": pagination.total,
                "page": page,
                "per_page": per_page,
                "pages": pagination.pages,
            }
        ),
        200,
    )


@products_bp.route("/recommendations", methods=["GET"])
@jwt_required()
def get_recommendations():
    current_user_id = int(get_jwt_identity())
    limit = request.args.get("limit", 10, type=int)
    recommendations = recommender.get_recommendations(current_user_id, limit=limit)

    return (
        jsonify(
            {
                "recommendations": [
                    {
                        "product": rec["product"].to_dict(),
                        "score": rec["score"],
                        "reason": rec["reason"],
                    }
                    for rec in recommendations
                ]
            }
        ),
        200,
    )


@products_bp.route("/categories", methods=["GET"])
def list_categories():
    categories = Category.query.order_by(Category.sort_order.asc(), Category.id.asc()).all()
    return jsonify({"categories": [category.to_dict() for category in categories]}), 200
