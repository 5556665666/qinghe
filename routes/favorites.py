"""Favorite routes."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models import Product, User, UserRole, db
from models import Favorite
from recommender import recommender

favorites_bp = Blueprint("favorites", __name__)


@favorites_bp.route("/", methods=["GET"])
@jwt_required()
def get_favorites():
    """获取当前用户的收藏夹"""
    try:
        current_user_id = int(get_jwt_identity())
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 20, type=int)
        
        pagination = Favorite.query.filter_by(user_id=current_user_id)\
            .order_by(Favorite.created_at.desc())\
            .paginate(page=page, per_page=per_page, error_out=False)
        
        return jsonify({
            "favorites": [fav.to_dict() for fav in pagination.items],
            "total": pagination.total,
            "page": page,
        }), 200
    except Exception as e:
        print(f"Error in get_favorites: {str(e)}")
        return jsonify({"error": str(e)}), 500


@favorites_bp.route("/", methods=["POST"])
@jwt_required()
def add_favorite():
    """添加到收藏夹"""
    try:
        current_user_id = int(get_jwt_identity())
        print(f"add_favorite: current_user_id={current_user_id}")
        
        user = User.query.get(current_user_id)
        if not user or user.role != UserRole.BUYER:
            return jsonify({"error": "只有买家可以收藏商品"}), 403
        
        data = request.get_json() or {}
        print(f"add_favorite: data={data}")
        
        product_id = data.get("product_id")
        
        if not product_id:
            return jsonify({"error": "商品 ID 不能为空"}), 400
        
        product = Product.query.get(product_id)
        if not product or product.status != "active":
            return jsonify({"error": "商品不存在或已下架"}), 404
        
        # 检查是否已经收藏
        existing = Favorite.query.filter_by(
            user_id=current_user_id,
            product_id=product_id
        ).first()
        if existing:
            return jsonify({"error": "该商品已在收藏夹中"}), 400
        
        favorite = Favorite(
            user_id=current_user_id,
            product_id=product_id,
        )
        db.session.add(favorite)
        db.session.commit()

        # 记录收藏行为，供推荐系统使用
        try:
            recommender.record_behavior(current_user_id, product_id, "collect")
        except Exception:
            pass

        return jsonify({"message": "收藏成功", "favorite": favorite.to_dict()}), 201
    except Exception as e:
        print(f"Error in add_favorite: {str(e)}")
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@favorites_bp.route("/<int:product_id>", methods=["DELETE"])
@jwt_required()
def remove_favorite(product_id):
    """从收藏夹移除"""
    try:
        current_user_id = int(get_jwt_identity())
        print(f"remove_favorite: current_user_id={current_user_id}, product_id={product_id}")
        
        favorite = Favorite.query.filter_by(
            user_id=current_user_id,
            product_id=product_id
        ).first()
        
        if not favorite:
            return jsonify({"error": "收藏夹中不存在该商品"}), 404
        
        db.session.delete(favorite)
        db.session.commit()
        return jsonify({"message": "已取消收藏"}), 200
    except Exception as e:
        print(f"Error in remove_favorite: {str(e)}")
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@favorites_bp.route("/check", methods=["GET"])
@jwt_required()
def check_favorite():
    """检查商品是否在收藏夹中"""
    try:
        current_user_id = int(get_jwt_identity())
        print(f"check_favorite: current_user_id={current_user_id}")
        
        product_id = request.args.get("product_id", type=int)
        print(f"check_favorite: product_id={product_id}")
        
        if not product_id:
            return jsonify({"error": "商品 ID 不能为空"}), 400
        
        favorite = Favorite.query.filter_by(
            user_id=current_user_id,
            product_id=product_id
        ).first()
        
        return jsonify({"is_favorite": bool(favorite)}), 200
    except Exception as e:
        print(f"Error in check_favorite: {str(e)}")
        return jsonify({"error": str(e)}), 500
