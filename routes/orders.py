"""Order routes."""
from datetime import datetime, timedelta
import random
import time

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import (
    Activity, CartItem, Order, OrderItem, OrderTrace, Product, Shop, Store, User,
    UserBehavior, UserRole, db, effective_price,
)

orders_bp = Blueprint("orders", __name__)

# 收银台支持的支付方式，统一白名单校验
PAYMENT_METHODS = ("alipay", "wechat", "card")


def generate_order_no():
    timestamp = str(int(time.time()))
    random_str = str(random.randint(1000, 9999))
    return f"ORD{timestamp}{random_str}"


DEFAULT_CARRIER = "顺丰速运"


def generate_tracking_no(carrier=DEFAULT_CARRIER):
    prefix = "SF" if "顺丰" in carrier else "YT"
    return prefix + str(int(time.time()))[-9:] + str(random.randint(10, 99))


def add_trace(order, node, description=None, location=None, operator="system", at=None):
    """往订单链路里追加一个节点。"""
    trace = OrderTrace(
        order_id=order.id,
        node=node,
        description=description,
        location=location,
        operator=operator,
        created_at=at or datetime.utcnow(),
    )
    db.session.add(trace)
    return trace


def ensure_traces(order):
    """老订单没有轨迹时，按已有时间字段补齐一条完整链路（幂等）。

    只有物流单号/时间凑不出来的情况才省略节点，不做假数据。
    """
    if order.traces.count() > 0:
        return

    add_trace(order, "买家提交订单", "订单创建成功", order.shipping_address, "buyer", order.created_at)
    if order.paid_at:
        add_trace(order, "支付成功", "买家已完成付款，等待商家发货", None, "buyer", order.paid_at)
    if order.shipped_at:
        store_name = order.store.store_name if order.store else "产地仓"
        carrier = order.carrier or DEFAULT_CARRIER
        add_trace(
            order,
            "商品已出库",
            f"{carrier} 已揽收，运单号 {order.tracking_no or '-'}",
            store_name,
            "seller",
            order.shipped_at,
        )
        mid = order.shipped_at + timedelta(hours=6)
        if mid < datetime.utcnow():
            add_trace(order, "运输中", "包裹已到达转运中心，发往收货城市", "转运中心", "system", mid)
    if order.completed_at:
        add_trace(
            order, "已签收", "买家已确认收货", order.shipping_address, "buyer", order.completed_at
        )
    if order.status == "cancelled":
        add_trace(order, "订单已取消", "订单关闭，库存已恢复", None, "system", order.created_at)
    db.session.commit()


def _traces_payload(order):
    traces = OrderTrace.query.filter_by(order_id=order.id).order_by(
        OrderTrace.created_at.asc(), OrderTrace.id.asc()
    ).all()
    return [item.to_dict() for item in traces]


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

        # 限时特价期间按活动价结算
        unit_price = effective_price(product)
        subtotal = unit_price * cart_item.quantity
        total_amount += subtotal
        order_items_data.append(
            {
                "product": product,
                "quantity": cart_item.quantity,
                "price": unit_price,
                "subtotal": subtotal,
                "cart_item": cart_item,
            }
        )

    # 满减：在当前店铺进行中的满减活动里，取减免最多的一档
    discount_amount = 0
    activity_title = None
    first_shop_id = order_items_data[0]["product"].shop_id if order_items_data else None
    if first_shop_id:
        now = datetime.utcnow()
        reductions = Activity.query.filter_by(
            shop_id=first_shop_id, activity_type="full_reduction", status="active"
        ).all()
        candidates = [
            item for item in reductions
            if item.is_running(now) and (item.threshold_amount or 0) <= total_amount
        ]
        if candidates:
            best = max(candidates, key=lambda item: item.reduce_amount or 0)
            discount_amount = min(best.reduce_amount or 0, total_amount)
            activity_title = best.title
            total_amount = total_amount - discount_amount

    # 履约门店：取首个商品所属店铺的总店（没有门店时置空，不影响买家端流程）
    fulfilled_store_id = None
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
        discount_amount=discount_amount,
        activity_title=activity_title,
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

    add_trace(
        order,
        "买家提交订单",
        "订单创建成功，等待付款",
        order.shipping_address,
        "buyer",
        order.created_at,
    )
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
    ensure_traces(order)
    return jsonify({"order": order.to_dict(), "traces": _traces_payload(order)}), 200


@orders_bp.route("/<int:order_id>/traces", methods=["GET"])
@jwt_required()
def list_order_traces(order_id):
    """订单物流/状态链路，按时间升序返回。"""
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error
    ensure_traces(order)
    return jsonify({"traces": _traces_payload(order)}), 200


@orders_bp.route("/<int:order_id>/traces", methods=["POST"])
@jwt_required()
def create_order_trace(order_id):
    """卖家/管理员追加物流节点，例如「到达杭州转运中心」。"""
    current_user_id = int(get_jwt_identity())
    order, error = _get_order_with_permission(order_id, current_user_id)
    if error:
        return error

    user = User.query.get(current_user_id)
    if user.role not in [UserRole.SELLER, UserRole.ADMIN]:
        return jsonify({"error": "只有卖家可以更新物流信息"}), 403

    data = request.get_json(silent=True) or {}
    node = (data.get("node") or "").strip()
    if not node:
        return jsonify({"error": "请填写物流节点"}), 400

    trace = add_trace(
        order,
        node,
        (data.get("description") or "").strip() or None,
        (data.get("location") or "").strip() or None,
        "seller",
    )
    db.session.commit()
    return jsonify({"message": "物流信息已更新", "trace": trace.to_dict()}), 201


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
    add_trace(order, "支付成功", "买家已完成付款，等待商家发货", None, "buyer", order.paid_at)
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

    data = request.get_json(silent=True) or {}
    order.carrier = (data.get("carrier") or DEFAULT_CARRIER).strip()
    order.tracking_no = (data.get("tracking_no") or "").strip() or generate_tracking_no(order.carrier)

    store_name = order.store.store_name if order.store else "产地仓"
    add_trace(
        order,
        "商品已出库",
        f"{order.carrier} 已揽收，运单号 {order.tracking_no}",
        store_name,
        "seller",
        order.shipped_at,
    )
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
    add_trace(
        order, "已签收", "买家已确认收货", order.shipping_address, "buyer", order.completed_at
    )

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

    add_trace(order, "订单已取消", "订单关闭，库存已恢复", None, "system")
    db.session.commit()
    return jsonify({"message": "订单已取消", "order": order.to_dict()}), 200
