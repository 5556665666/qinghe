"""买卖家客服聊天

买家端（/api/chat）：
  GET  /conversation        当前买家与店铺的会话 + 历史消息
  POST /messages            买家发送消息
  POST /read                清除买家未读数
  GET  /unread              未读数（用于悬浮按钮角标）

卖家端（/api/seller/chat）：
  GET  /conversations                     会话列表（按最后消息时间倒序）
  GET  /conversations/<id>/messages       某个买家的聊天记录
  POST /conversations/<id>/messages       卖家回复
  POST /conversations/<id>/read           清除卖家未读数

说明：用轮询实现近实时沟通，不引入 WebSocket，部署成本最低。
"""
from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import ChatMessage, Conversation, Shop, User, UserRole, db

chat_bp = Blueprint("chat", __name__)
seller_chat_bp = Blueprint("seller_chat", __name__)

MAX_CONTENT_LENGTH = 500


def _require_buyer():
    user = User.query.get(int(get_jwt_identity()))
    if not user or user.role != UserRole.BUYER:
        return None, (jsonify({"error": "仅买家可发起咨询"}), 403)
    return user, None


def _require_seller():
    user = User.query.get(int(get_jwt_identity()))
    if not user or user.role != UserRole.SELLER:
        return None, None, (jsonify({"error": "无权访问"}), 403)

    shop = Shop.query.filter_by(owner_id=user.id).first()
    if not shop:
        return None, None, (jsonify({"error": "您还没有店铺"}), 404)
    return user, shop, None


def _get_or_create_conversation(shop, buyer):
    conversation = Conversation.query.filter_by(shop_id=shop.id, buyer_id=buyer.id).first()
    if not conversation:
        conversation = Conversation(shop_id=shop.id, buyer_id=buyer.id)
        db.session.add(conversation)
        db.session.commit()
    return conversation


def _clean_content(value):
    return str(value or "").strip()[:MAX_CONTENT_LENGTH]


def _touch(conversation, message):
    """更新会话摘要与未读数。"""
    conversation.last_message = message.content[:60]
    conversation.last_message_at = message.created_at or datetime.utcnow()
    if message.sender_role == "buyer":
        conversation.seller_unread = (conversation.seller_unread or 0) + 1
    else:
        conversation.buyer_unread = (conversation.buyer_unread or 0) + 1


def _messages_payload(conversation, limit=200):
    messages = (
        ChatMessage.query.filter_by(conversation_id=conversation.id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
        .all()
    )
    return [item.to_dict() for item in reversed(messages)]


@chat_bp.route("/conversation", methods=["GET"], strict_slashes=False)
@jwt_required()
def buyer_conversation():
    buyer, error = _require_buyer()
    if error:
        return error

    shop = Shop.query.order_by(Shop.id.asc()).first()
    if not shop:
        return jsonify({"error": "店铺尚未开业"}), 404

    conversation = _get_or_create_conversation(shop, buyer)
    conversation.buyer_unread = 0
    db.session.commit()

    return (
        jsonify(
            {
                "conversation": conversation.to_dict("buyer"),
                "shop_name": shop.shop_name,
                "messages": _messages_payload(conversation),
            }
        ),
        200,
    )


@chat_bp.route("/messages", methods=["POST"], strict_slashes=False)
@jwt_required()
def buyer_send_message():
    buyer, error = _require_buyer()
    if error:
        return error

    content = _clean_content((request.get_json() or {}).get("content"))
    if not content:
        return jsonify({"error": "消息内容不能为空"}), 400

    shop = Shop.query.order_by(Shop.id.asc()).first()
    if not shop:
        return jsonify({"error": "店铺尚未开业"}), 404

    conversation = _get_or_create_conversation(shop, buyer)
    chat_message = ChatMessage(
        conversation_id=conversation.id,
        sender_id=buyer.id,
        sender_role="buyer",
        content=content,
        created_at=datetime.utcnow(),
    )
    db.session.add(chat_message)
    db.session.flush()
    _touch(conversation, chat_message)
    db.session.commit()

    return jsonify({"message": "已发送", "chat_message": chat_message.to_dict()}), 201


@chat_bp.route("/read", methods=["POST"], strict_slashes=False)
@jwt_required()
def buyer_mark_read():
    buyer, error = _require_buyer()
    if error:
        return error

    Conversation.query.filter_by(buyer_id=buyer.id).update({"buyer_unread": 0})
    db.session.commit()
    return jsonify({"message": "已读"}), 200


@chat_bp.route("/unread", methods=["GET"], strict_slashes=False)
@jwt_required()
def buyer_unread():
    buyer, error = _require_buyer()
    if error:
        return error

    total = (
        db.session.query(db.func.sum(Conversation.buyer_unread))
        .filter(Conversation.buyer_id == buyer.id)
        .scalar()
        or 0
    )
    return jsonify({"unread": int(total)}), 200


@seller_chat_bp.route("/conversations", methods=["GET"], strict_slashes=False)
@jwt_required()
def seller_conversations():
    user, shop, error = _require_seller()
    if error:
        return error

    conversations = (
        Conversation.query.filter_by(shop_id=shop.id)
        .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
        .all()
    )
    unread_total = sum(item.seller_unread or 0 for item in conversations)

    return (
        jsonify(
            {
                "conversations": [item.to_dict("seller") for item in conversations],
                "unread_total": unread_total,
                "shop_name": shop.shop_name,
            }
        ),
        200,
    )


@seller_chat_bp.route("/conversations/<int:conversation_id>/messages", methods=["GET"])
@jwt_required()
def seller_messages(conversation_id):
    user, shop, error = _require_seller()
    if error:
        return error

    conversation = Conversation.query.get(conversation_id)
    if not conversation or conversation.shop_id != shop.id:
        return jsonify({"error": "会话不存在"}), 404

    conversation.seller_unread = 0
    db.session.commit()

    return (
        jsonify(
            {
                "conversation": conversation.to_dict("seller"),
                "messages": _messages_payload(conversation),
            }
        ),
        200,
    )


@seller_chat_bp.route("/conversations/<int:conversation_id>/messages", methods=["POST"])
@jwt_required()
def seller_reply(conversation_id):
    user, shop, error = _require_seller()
    if error:
        return error

    conversation = Conversation.query.get(conversation_id)
    if not conversation or conversation.shop_id != shop.id:
        return jsonify({"error": "会话不存在"}), 404

    content = _clean_content((request.get_json() or {}).get("content"))
    if not content:
        return jsonify({"error": "消息内容不能为空"}), 400

    chat_message = ChatMessage(
        conversation_id=conversation.id,
        sender_id=user.id,
        sender_role="seller",
        content=content,
        created_at=datetime.utcnow(),
    )
    db.session.add(chat_message)
    db.session.flush()
    _touch(conversation, chat_message)
    db.session.commit()

    return jsonify({"message": "已发送", "chat_message": chat_message.to_dict()}), 201


@seller_chat_bp.route("/conversations/<int:conversation_id>/read", methods=["POST"])
@jwt_required()
def seller_mark_read(conversation_id):
    user, shop, error = _require_seller()
    if error:
        return error

    conversation = Conversation.query.get(conversation_id)
    if not conversation or conversation.shop_id != shop.id:
        return jsonify({"error": "会话不存在"}), 404

    conversation.seller_unread = 0
    db.session.commit()
    return jsonify({"message": "已读"}), 200
