"""Review routes."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import Order, Product, Review, User, UserRole, db

reviews_bp = Blueprint("reviews", __name__)


def _sync_product_stats(product_id):
    """重新计算并同步商品的评分和评价数量"""
    from sqlalchemy import func

    stats = db.session.query(
        func.count(Review.id), func.avg(Review.rating)
    ).filter_by(product_id=product_id).first()

    product = Product.query.get(product_id)
    if product:
        product.review_count = stats[0] or 0
        product.rating = round(float(stats[1]), 1) if stats[1] else 0.0
        db.session.commit()


@reviews_bp.route("/products/<int:product_id>", methods=["GET"])
def get_product_reviews(product_id):
    """获取商品的所有评价"""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    with_media = request.args.get("with_media", type=bool)
    
    query = Review.query.filter_by(product_id=product_id)
    
    if with_media:
        query = query.filter(Review.images.isnot(None))
    
    pagination = query.order_by(Review.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    
    return jsonify({
        "reviews": [review.to_dict() for review in pagination.items],
        "total": pagination.total,
        "page": page,
    }), 200


@reviews_bp.route("/", methods=["POST"])
@jwt_required()
def create_review():
    """创建评价"""
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user or user.role != UserRole.BUYER:
        return jsonify({"error": "只有买家可以评价"}), 403
    
    data = request.get_json() or {}
    
    product_id = data.get("product_id")
    order_id = data.get("order_id")
    rating = data.get("rating")
    content = data.get("content", "")
    images = data.get("images")
    
    if not product_id or not order_id or not rating:
        return jsonify({"error": "缺少必要参数"}), 400
    
    if rating < 1 or rating > 5:
        return jsonify({"error": "评分必须在 1-5 之间"}), 400
    
    # 验证订单是否存在且属于当前用户
    order = Order.query.get(order_id)
    if not order or order.buyer_id != current_user_id:
        return jsonify({"error": "订单不存在或无权评价"}), 404
    
    # 验证订单是否已完成
    if order.status != "completed":
        return jsonify({"error": "只能对已完成的订单进行评价"}), 400
    
    # 验证是否已经评价过该商品
    existing_review = Review.query.filter_by(
        user_id=current_user_id,
        product_id=product_id,
        order_id=order_id
    ).first()
    if existing_review:
        return jsonify({"error": "您已经评价过该商品"}), 400
    
    # 验证订单中是否包含该商品
    order_item = next(
        (item for item in order.items if item.product_id == product_id),
        None
    )
    if not order_item:
        return jsonify({"error": "订单中不包含该商品"}), 400
    
    import json
    review = Review(
        user_id=current_user_id,
        product_id=product_id,
        order_id=order_id,
        rating=rating,
        content=content.strip() if content else "",
        images=json.dumps(images) if images else None,
    )
    
    db.session.add(review)
    db.session.commit()

    _sync_product_stats(product_id)

    return jsonify({"message": "评价成功", "review": review.to_dict()}), 201


@reviews_bp.route("/<int:review_id>", methods=["PUT"])
@jwt_required()
def update_review(review_id):
    """修改评价"""
    current_user_id = int(get_jwt_identity())
    review = Review.query.get(review_id)
    if not review:
        return jsonify({"error": "评价不存在"}), 404
    
    if review.user_id != current_user_id:
        return jsonify({"error": "无权修改该评价"}), 403
    
    data = request.get_json() or {}
    
    if "rating" in data:
        rating = data["rating"]
        if rating < 1 or rating > 5:
            return jsonify({"error": "评分必须在 1-5 之间"}), 400
        review.rating = rating
    
    if "content" in data:
        review.content = data["content"].strip()
    
    if "images" in data:
        import json
        review.images = json.dumps(data["images"]) if data["images"] else None

    db.session.commit()

    _sync_product_stats(review.product_id)

    return jsonify({"message": "评价已更新", "review": review.to_dict()}), 200


@reviews_bp.route("/<int:review_id>", methods=["DELETE"])
@jwt_required()
def delete_review(review_id):
    """删除评价"""
    current_user_id = int(get_jwt_identity())
    review = Review.query.get(review_id)
    if not review:
        return jsonify({"error": "评价不存在"}), 404
    
    if review.user_id != current_user_id:
        return jsonify({"error": "无权删除该评价"}), 403
    
    product_id = review.product_id
    db.session.delete(review)
    db.session.commit()

    _sync_product_stats(product_id)

    return jsonify({"message": "评价已删除"}), 200


@reviews_bp.route("/my", methods=["GET"])
@jwt_required()
def get_my_reviews():
    """获取当前用户的评价"""
    current_user_id = int(get_jwt_identity())
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    order_id = request.args.get("order_id", type=int)

    query = Review.query.filter_by(user_id=current_user_id)
    if order_id:
        query = query.filter_by(order_id=order_id)

    pagination = query\
        .order_by(Review.created_at.desc())\
        .paginate(page=page, per_page=per_page, error_out=False)
    
    return jsonify({
        "reviews": [review.to_dict() for review in pagination.items],
        "total": pagination.total,
        "page": page,
    }), 200
