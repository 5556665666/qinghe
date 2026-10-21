"""Order routes."""
from datetime import datetime
import random
import time

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import CartItem, Order, OrderItem, Product, Shop, Store, User, UserBehavior, UserRole, db

orders_bp = Blueprint("orders", __name__)

# 收银台支持的支付方式，统一白名单校验
PAYMENT_METHODS = ("alipay", "wechat", "card")


def generate_order_no():
    timestamp = str(int(time.time()))
    random_str = str(random.randint(1000, 9999))
    return f"ORD{timestamp}{random_str}"


def _get_order_with_permission(order_id, current_user_id):
    order = Order.query.get(order_id)
    if not order:
        return None, (jsonify({"error": "订单不存在"}), 404)

    user = User.query.get(current_user_id)
    if not user:
        return None, (jsonify({"error": "用户不存在"}), 404)

    if user.role == UserRole.ADMIN:
        return order, None

    if user.role == UserRole.BUYER:
        if order.buyer_id != current_user_id:
            return None, (jsonify({"error": "无权查看此订单"}), 403)
        return order, None

    if user.role == UserRole.SELLER:
        shop = Shop.query.filter_by(owner_id=current_user_id).first()
        if not shop:
            return None, (jsonify({"error": "您还没有店铺"}), 404)

        owns_order = (
            db.session.query(OrderItem.id)
            .join(Product, OrderItem.product_id == Product.id)
            .filter(OrderItem.order_id == order.id, Product.shop_id == shop.id)
            .first()
        )
        if not owns_order:
            return None, (jsonify({"error": "无权查看此订单"}), 403)
        return order, None

    return None, (jsonify({"error": "无效角色"}), 403)


@orders_bp.route("/", methods=["POST"], strict_slashes=False)
@jwt_required()
def create_order():
    current_user_id = int(get_jwt_identity())
    data = request.get_json() or {}
    cart_item_ids = data.get("cart_item_ids") or []
    if not cart_item_ids:
        return jsonify({"error": "请选择要结算的商品"}), 400

    user = User.query.get(current_user_id)
    cart_items = (
        CartItem.query.filter(
            CartItem.id.in_(cart_item_ids),
            CartItem.user_id == current_user_id,
            CartItem.selected == True,
        )
        .order_by(CartItem.created_at.asc())
        .all()
    )
    if not cart_items:
        return jsonify({"error": "没有选中的商品"}), 400

    # 发货前必须完善收货地址和联系电话
    shipping_address = data.get("shipping_address") or user.address
    if not (shipping_address and str(shipping_address).strip()):
        return jsonify({"error": "请先在个人中心完善收货地址，否则无法发货"}), 400
    if not (user.phone and str(user.phone).strip()):
        return jsonify({"error": "请先在个人中心完善联系电话，否则无法发货"}), 400

    total_amount = 0
    order_items_data = []
    for cart_item in cart_items:
        product = Product.query.get(cart_item.product_id)
        if not product or product.status != "active":
            return jsonify({"error": f"商品 {product.name if product else '未知'} 已下架"}), 400
        if product.stock < cart_item.quantity:
            return jsonify({"error": f"商品 {product.name} 库存不足"}), 400

        subtotal = product.price * cart_item.quantity
        total_amount += subtotal
        order_items_data.append(
            {
                "product": product,
                "quantity": cart_item.quantity,
                "price": product.price,
                "subtotal": subtotal,
                "cart_item": cart_item,
            }
        )

    # 履约门店：取首个商品所属店铺的总店（没有门店时置空，不影响买家端流程）
    fulfilled_store_id = None
    first_shop_id = order_items_data[0]["product"].shop_id if order_items_data else None
    if first_shop_id:
        store = (
            Store.query.filter_by(shop_id=first_shop_id, store_type="flagship").first()
            or Store.query.filter_by(shop_id=first_shop_id).first()
        )
        fulfilled_store_id = store.id if store else None

    order = Order(
        order_no=generate_order_no(),
        buyer_id=current_user_id,
        store_id=fulfilled_store_id,
        total_amount=total_amount,
        status="pending",
        payment_method=data.get("payment_method"),
        shipping_address=data.get("shipping_address") or user.address,
        remark=data.get("remark"),
    )
    db.session.add(order)
    db.session.flush()

    for item_data in order_items_data:
        order_item = OrderItem(
            order_id=order.id,
            product_id=item_data["product"].id,
            quantity=item_data["quantity"],
            price=item_data["price"],
            subtotal=item_data["subtotal"],
        )
        db.session.add(order_item)
        item_data["product"].stock -= item_data["quantity"]
        item_data["product"].sales += item_data["quantity"]
        db.session.delete(item_data["cart_item"])

    db.session.commit()
    return jsonify({"message": "订单创建成功", "order": order.to_dict()}), 201


@orders_bp.route("/", methods=["GET"], strict_slashes=False)
@jwt_required()
def list_orders():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    status = request.args.get("status")

    if user.role == UserRole.BUYER:
        query = Order.query.filter_by(buyer_id=current_user_id)
    elif user.role == UserRole.SELLER:
        shop = Shop.query.filter_by(owner_id=current_user_id).first()
        if not shop:
            query = Order.query.filter(False)
        else:
            query = (
                Order.query.join(OrderItem, Order.id == OrderItem.order_id)
                .join(Product, OrderItem.product_id == Product.id)
                .filter(Product.shop_id == shop.id)
                .distinct()
            )
    elif user.role == UserRole.ADMIN:
        query = Order.query
    else:
        return jsonify({"error": "无效角色"}), 403

    if status:
        query = query.filter(Order.status == status)

    pagination = query.order_by(Order.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return (
        jsonify(
            {
                "orders": [order.to_dict() for order in pagination.items],
                "total": pagination.total,
                "page": page,
                "per_page": per_page,
                "pages": pagination.pages,
            }
        ),
        200,
    )


@orders_bp.route("/<int:order_id>", methods=["GET"])
@jwt_required()
def get_order(order_id):
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error
    return jsonify({"order": order.to_dict()}), 200


@orders_bp.route("/<int:order_id>/pay", methods=["POST"])
@jwt_required()
def pay_order(order_id):
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error
    if order.buyer_id != current_user_id:
        return jsonify({"error": "无权操作此订单"}), 403
    if order.status != "pending":
        return jsonify({"error": "订单状态不正确"}), 400

    data = request.get_json() or {}
    pay_password = (data.get("pay_password") or "").strip()
    if not pay_password:
        return jsonify({"error": "请输入支付密码"}), 400

    buyer = User.query.get(current_user_id)
    if not buyer.pay_password_hash:
        return jsonify({"error": "该账号未设置支付密码，无法完成支付"}), 400
    if not buyer.check_pay_password(pay_password):
        return jsonify({"error": "支付密码错误"}), 400

    payment_method = data.get("payment_method") or "alipay"
    if payment_method not in PAYMENT_METHODS:
        return jsonify({"error": "不支持的支付方式"}), 400

    order.status = "paid"
    order.paid_at = datetime.utcnow()
    order.payment_method = payment_method
    db.session.commit()
    return jsonify({"message": "支付成功", "order": order.to_dict()}), 200


@orders_bp.route("/<int:order_id>/ship", methods=["POST"])
@jwt_required()
def ship_order(order_id):
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error

    user = User.query.get(current_user_id)
    if user.role not in [UserRole.SELLER, UserRole.ADMIN]:
        return jsonify({"error": "无权操作"}), 403
    if order.status != "paid":
        return jsonify({"error": "订单状态不正确"}), 400

    order.status = "shipped"
    order.shipped_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"message": "发货成功", "order": order.to_dict()}), 200


@orders_bp.route("/<int:order_id>/complete", methods=["POST"])
@jwt_required()
def complete_order(order_id):
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error
    if order.buyer_id != current_user_id:
        return jsonify({"error": "无权操作此订单"}), 403
    if order.status != "shipped":
        return jsonify({"error": "订单状态不正确"}), 400

    order.status = "completed"
    order.completed_at = datetime.utcnow()

    for item in order.items:
        behavior = UserBehavior(
            user_id=current_user_id,
            product_id=item.product_id,
            behavior_type="purchase",
        )
        db.session.add(behavior)

    db.session.commit()
    return jsonify({"message": "订单已完成", "order": order.to_dict()}), 200


@orders_bp.route("/<int:order_id>/cancel", methods=["POST"])
@jwt_required()
def cancel_order(order_id):
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error
    if order.buyer_id != current_user_id:
        return jsonify({"error": "无权操作此订单"}), 403
    if order.status not in ["pending", "paid"]:
        return jsonify({"error": "订单状态不允许取消"}), 400

    order.status = "cancelled"
    for item in order.items:
        item.product.stock += item.quantity
        item.product.sales = max(item.product.sales - item.quantity, 0)

    db.session.commit()
    return jsonify({"message": "订单已取消", "order": order.to_dict()}), 200
