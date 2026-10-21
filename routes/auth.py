"""Authentication routes."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt_identity,
    jwt_required,
)

from config import Config
from models import Shop, User, UserRole, db

auth_bp = Blueprint("auth", __name__)


def _ensure_seller_shop(user):
    shop = Shop.query.filter_by(owner_id=user.id).first()
    if shop:
        return shop

    shop = Shop(
        owner_id=user.id,
        shop_name=f"{user.username}的店铺",
        description="欢迎来到我的店铺",
        is_verified=False,
    )
    db.session.add(shop)
    db.session.flush()
    return shop


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json() or {}

    required_fields = ["username", "email", "password", "role"]
    for field in required_fields:
        if not data.get(field):
            return jsonify({"error": f"{field} is required"}), 400

    username = data["username"].strip()
    email = data["email"].strip()

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "用户名已存在"}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "邮箱已被注册"}), 400

    try:
        role = UserRole(data["role"])
    except ValueError:
        return jsonify({"error": "无效的用户角色"}), 400

    user = User(
        username=username,
        email=email,
        role=role,
        phone=data.get("phone"),
        address=data.get("address"),
    )
    user.set_password(data["password"])
    # 支付密码独立于登录密码，注册时统一初始化为演示密码，用户可在个人中心修改
    user.set_pay_password(Config.DEFAULT_PAY_PASSWORD)

    db.session.add(user)
    db.session.flush()

    if role == UserRole.SELLER:
        _ensure_seller_shop(user)

    db.session.commit()

    return jsonify({"message": "注册成功", "user": user.to_dict()}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}

    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password:
        return jsonify({"error": "用户名和密码不能为空"}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "用户名或密码错误"}), 401

    if not user.is_active:
        return jsonify({"error": "账号已被禁用"}), 403

    access_token = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))

    return (
        jsonify(
            {
                "message": "登录成功",
                "access_token": access_token,
                "refresh_token": refresh_token,
                "user": user.to_dict(),
            }
        ),
        200,
    )


@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    current_user_id = get_jwt_identity()
    access_token = create_access_token(identity=current_user_id)
    return jsonify({"access_token": access_token}), 200


@auth_bp.route("/profile", methods=["GET"])
@jwt_required()
def get_profile():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user:
        return jsonify({"error": "用户不存在"}), 404

    payload = {"user": user.to_dict()}
    if user.role == UserRole.SELLER and user.shop:
        payload["shop"] = user.shop.to_dict()
    return jsonify(payload), 200


@auth_bp.route("/profile", methods=["PUT"])
@jwt_required()
def update_profile():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user:
        return jsonify({"error": "用户不存在"}), 404

    data = request.get_json() or {}
    for field in ["nickname", "phone", "address", "avatar"]:
        if field in data:
            setattr(user, field, data[field])

    db.session.commit()
    return jsonify({"message": "更新成功", "user": user.to_dict()}), 200


@auth_bp.route("/change-password", methods=["POST"])
@jwt_required()
def change_password():
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)
    if not user:
        return jsonify({"error": "用户不存在"}), 404

    data = request.get_json() or {}
    old_password = data.get("old_password") or ""
    new_password = data.get("new_password") or ""

    if not old_password or not new_password:
        return jsonify({"error": "请输入原密码和新密码"}), 400

    if not user.check_password(old_password):
        return jsonify({"error": "原密码错误"}), 400

    user.set_password(new_password)
    db.session.commit()
    return jsonify({"message": "密码修改成功"}), 200


@auth_bp.route("/users", methods=["GET"])
@jwt_required()
def list_users():
    current_user_id = int(get_jwt_identity())
    current_user = User.query.get(current_user_id)
    if not current_user or current_user.role != UserRole.ADMIN:
        return jsonify({"error": "无权访问"}), 403

    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify({"users": [user.to_dict() for user in users]}), 200


@auth_bp.route("/users/<int:user_id>", methods=["PUT"])
@jwt_required()
def update_user(user_id):
    current_user_id = int(get_jwt_identity())
    current_user = User.query.get(current_user_id)
    if not current_user or current_user.role != UserRole.ADMIN:
        return jsonify({"error": "无权访问"}), 403

    user = User.query.get(user_id)
    if not user:
        return jsonify({"error": "用户不存在"}), 404

    data = request.get_json() or {}

    if "is_active" in data:
        user.is_active = bool(data["is_active"])

    if "role" in data:
        try:
            user.role = UserRole(data["role"])
        except ValueError:
            return jsonify({"error": "无效的角色"}), 400

        if user.role == UserRole.SELLER:
            _ensure_seller_shop(user)

    db.session.commit()
    return jsonify({"message": "更新成功", "user": user.to_dict()}), 200
