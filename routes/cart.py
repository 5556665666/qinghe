"""Cart routes."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import CartItem, Product, db
from recommender import recommender

cart_bp = Blueprint("cart", __name__)


@cart_bp.route("/", methods=["GET"], strict_slashes=False)
@jwt_required()
def get_cart():
    current_user_id = int(get_jwt_identity())
    cart_items = CartItem.query.filter_by(user_id=current_user_id).order_by(CartItem.created_at.desc()).all()

    return (
        jsonify(
            {
                "cart_items": [item.to_dict() for item in cart_items],
                "total": sum(item.product.price * item.quantity for item in cart_items if item.product),
                "count": len(cart_items),
            }
        ),
        200,
    )


@cart_bp.route("/", methods=["POST"], strict_slashes=False)
@jwt_required()
def add_to_cart():
    current_user_id = int(get_jwt_identity())
    data = request.get_json() or {}

    product_id = data.get("product_id")
    quantity = int(data.get("quantity", 1))
    if not product_id:
        return jsonify({"error": "商品ID不能为空"}), 400
    if quantity <= 0:
        return jsonify({"error": "数量必须大于0"}), 400

    product = Product.query.get(product_id)
    if not product or product.status != "active":
        return jsonify({"error": "商品不存在或已下架"}), 404

    cart_item = CartItem.query.filter_by(user_id=current_user_id, product_id=product_id).first()
    next_quantity = quantity if not cart_item else cart_item.quantity + quantity
    if product.stock < next_quantity:
        return jsonify({"error": "库存不足"}), 400

    if cart_item:
        cart_item.quantity = next_quantity
    else:
        cart_item = CartItem(
            user_id=current_user_id,
            product_id=product_id,
            quantity=quantity,
        )
        db.session.add(cart_item)

    recommender.record_behavior(current_user_id, product_id, "add_cart")
    db.session.commit()
    return jsonify({"message": "已添加到购物车", "cart_item": cart_item.to_dict()}), 200


@cart_bp.route("/<int:item_id>", methods=["PUT"])
@jwt_required()
def update_cart_item(item_id):
    current_user_id = int(get_jwt_identity())
    cart_item = CartItem.query.get(item_id)
    if not cart_item or cart_item.user_id != current_user_id:
        return jsonify({"error": "购物车项不存在"}), 404

    data = request.get_json() or {}
    if "quantity" in data:
        quantity = int(data["quantity"])
        if quantity <= 0:
            return jsonify({"error": "数量必须大于0"}), 400

        product = Product.query.get(cart_item.product_id)
        if product and quantity > product.stock:
            return jsonify({"error": "库存不足"}), 400
        cart_item.quantity = quantity

    if "selected" in data:
        cart_item.selected = bool(data["selected"])

    db.session.commit()
    return jsonify({"message": "更新成功", "cart_item": cart_item.to_dict()}), 200


@cart_bp.route("/<int:item_id>", methods=["DELETE"])
@jwt_required()
def remove_from_cart(item_id):
    current_user_id = int(get_jwt_identity())
    cart_item = CartItem.query.get(item_id)
    if not cart_item or cart_item.user_id != current_user_id:
        return jsonify({"error": "购物车项不存在"}), 404

    db.session.delete(cart_item)
    db.session.commit()
    return jsonify({"message": "已从购物车移除"}), 200


@cart_bp.route("/clear", methods=["DELETE"], strict_slashes=False)
@jwt_required()
def clear_cart():
    current_user_id = int(get_jwt_identity())
    CartItem.query.filter_by(user_id=current_user_id).delete()
    db.session.commit()
    return jsonify({"message": "购物车已清空"}), 200
