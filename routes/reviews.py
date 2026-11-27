"""Review routes."""
from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import Order, Product, Review, Shop, User, UserRole, db

reviews_bp = Blueprint("reviews", __name__)
seller_reviews_bp = Blueprint("seller_reviews", __name__)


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


def _get_seller_shop(current_user_id):
    user = User.query.get(current_user_id)
    if not user or user.role not in [UserRole.SELLER, UserRole.ADMIN]:
        return None, (jsonify({"error": "只有卖家可以查看评价"}), 403)
    if user.role == UserRole.ADMIN:
        return None, None
    shop = Shop.query.filter_by(owner_id=current_user_id).first()
    if not shop:
        return None, (jsonify({"error": "您还没有店铺"}), 404)
    return shop, None


@seller_reviews_bp.route("", methods=["GET"], strict_slashes=False)
@jwt_required()
def list_seller_reviews():
    """卖家端评价列表：本店商品的买家评价 + 评分汇总，买家提交后即可实时看到。"""
    current_user_id = int(get_jwt_identity())
    shop, error = _get_seller_shop(current_user_id)
    if error:
        return error

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)
    rating = request.args.get("rating", type=int)
    keyword = (request.args.get("keyword") or "").strip()
    reply_state = request.args.get("reply_state")  # replied / pending

    product_query = db.session.query(Product.id)
    if shop is not None:
        product_query = product_query.filter(Product.shop_id == shop.id)
    product_ids = [row[0] for row in product_query.all()]

    if not product_ids:
        return jsonify({
            "reviews": [], "total": 0, "page": page,
            "summary": {"total": 0, "avg_rating": 0, "good_rate": 0,
                        "replied": 0, "pending": 0, "distribution": {}},
        }), 200

    base = Review.query.filter(Review.product_id.in_(product_ids))
    all_reviews = base.all()

    distribution = {str(star): 0 for star in range(5, 0, -1)}
    for item in all_reviews:
        key = str(item.rating)
        distribution[key] = distribution.get(key, 0) + 1
    total = len(all_reviews)
    avg_rating = round(sum(item.rating for item in all_reviews) / total, 1) if total else 0
    good_rate = round(
        sum(1 for item in all_reviews if item.rating >= 4) * 100 / total, 1
    ) if total else 0
    replied_count = sum(1 for item in all_reviews if item.seller_reply)

    query = base
    if rating:
        query = query.filter(Review.rating == rating)
    if reply_state == "replied":
        query = query.filter(Review.seller_reply.isnot(None))
    elif reply_state == "pending":
        query = query.filter(Review.seller_reply.is_(None))
    if keyword:
        like = f"%{keyword}%"
        query = query.join(Product, Review.product_id == Product.id).filter(
            db.or_(
                Review.content.ilike(like),
                Product.name.ilike(like),
                Review.seller_reply.ilike(like),
            )
        )

    pagination = query.order_by(Review.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return jsonify({
        "reviews": [review.to_dict() for review in pagination.items],
        "total": pagination.total,
        "page": page,
        "per_page": per_page,
        "pages": pagination.pages,
        "summary": {
            "total": total,
            "avg_rating": avg_rating,
            "good_rate": good_rate,
            "replied": replied_count,
            "pending": total - replied_count,
            "distribution": distribution,
        },
    }), 200


@seller_reviews_bp.route("/<int:review_id>/reply", methods=["POST"])
@jwt_required()
def reply_review(review_id):
    """卖家回复买家评价，买家商品页可立即看到。"""
    current_user_id = int(get_jwt_identity())
    shop, error = _get_seller_shop(current_user_id)
    if error:
        return error

    review = Review.query.get(review_id)
    if not review:
        return jsonify({"error": "评价不存在"}), 404

    product = Product.query.get(review.product_id)
    if shop is not None and (not product or product.shop_id != shop.id):
        return jsonify({"error": "无权回复该评价"}), 403

    data = request.get_json() or {}
    reply = (data.get("reply") or "").strip()
    if not reply:
        return jsonify({"error": "请填写回复内容"}), 400
    if len(reply) > 500:
        return jsonify({"error": "回复内容不能超过 500 字"}), 400

    review.seller_reply = reply
    review.replied_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"message": "回复成功", "review": review.to_dict()}), 200
