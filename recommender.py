"""
智能推荐引擎模块
实现基于协同过滤、内容推荐和热度推荐的混合推荐系统
"""
from datetime import datetime, timedelta
from collections import Counter
from models import db, Product, UserBehavior, Order, OrderItem, Recommendation


class RecommenderEngine:
    """推荐引擎核心类"""

    def __init__(self):
        self.weights = {
            'collaborative': 0.4,  # 协同过滤权重
            'content_based': 0.3,  # 内容推荐权重
            'popularity': 0.2,  # 热度推荐权重
            'personalized': 0.1  # 个性化权重
        }

    def get_recommendations(self, user_id, limit=10):
        """
        获取个性化推荐

        参数:
            user_id: 用户ID
            limit: 推荐数量

        返回:
            推荐商品列表
        """
        # 1. 基于用户的协同过滤
        collaborative_recs = self._collaborative_filtering(user_id, limit * 2)

        # 2. 基于内容的推荐
        content_recs = self._content_based_recommendation(user_id, limit * 2)

        # 3. 基于热度的推荐
        popularity_recs = self._popularity_based_recommendation(limit * 2)

        # 4. 个性化推荐（基于用户行为）
        personalized_recs = self._personalized_recommendation(user_id, limit * 2)

        # 5. 融合推荐结果
        final_recs = self._merge_recommendations(
            collaborative_recs,
            content_recs,
            popularity_recs,
            personalized_recs,
            limit
        )

        # 6. 过滤已购买和不可用商品
        filtered_recs = self._filter_unavailable(user_id, final_recs)

        return filtered_recs[:limit]

    def _collaborative_filtering(self, user_id, limit):
        """
        基于用户的协同过滤推荐
        找到相似用户喜欢的商品
        """
        # 获取目标用户的行为数据
        target_behaviors = db.session.query(UserBehavior).filter_by(
            user_id=user_id
        ).all()

        if not target_behaviors:
            return []

        # 获取目标用户浏览/购买过的商品ID
        target_products = set(b.product_id for b in target_behaviors)

        # 找到有相似行为的用户
        similar_users = db.session.query(
            UserBehavior.user_id,
            db.func.count(UserBehavior.id).label('common_count')
        ).filter(
            UserBehavior.product_id.in_(target_products),
            UserBehavior.user_id != user_id
        ).group_by(UserBehavior.user_id).order_by(
            db.desc('common_count')
        ).limit(20).all()

        if not similar_users:
            return []

        # 获取相似用户喜欢但目标用户未接触的商品
        candidate_products = {}
        for sim_user in similar_users:
            sim_user_id = sim_user.user_id
            sim_user_behaviors = db.session.query(UserBehavior).filter_by(
                user_id=sim_user_id
            ).all()

            for behavior in sim_user_behaviors:
                if behavior.product_id not in target_products:
                    if behavior.product_id not in candidate_products:
                        candidate_products[behavior.product_id] = 0
                    # 根据相似度加权
                    candidate_products[behavior.product_id] += sim_user.common_count * 0.1

        # 按得分排序
        sorted_products = sorted(
            candidate_products.items(),
            key=lambda x: x[1],
            reverse=True
        )

        recommendations = []
        for product_id, score in sorted_products[:limit]:
            product = Product.query.get(product_id)
            if product and product.status == 'active':
                recommendations.append({
                    'product': product,
                    'score': score,
                    'reason': '与您兴趣相似的用户也喜欢'
                })

        return recommendations

    def _content_based_recommendation(self, user_id, limit):
        """
        基于内容的推荐
        根据用户历史行为推荐相似商品
        """
        # 获取用户最近的行为
        recent_behaviors = db.session.query(UserBehavior).filter_by(
            user_id=user_id
        ).order_by(
            db.desc(UserBehavior.created_at)
        ).limit(50).all()

        if not recent_behaviors:
            return []

        # 统计用户偏好的品类和标签
        category_counter = Counter()
        tag_counter = Counter()

        for behavior in recent_behaviors:
            product = Product.query.get(behavior.product_id)
            if product:
                category_counter[product.category_id] += 1
                if product.tags:
                    tags = product.tags.split(',')
                    tag_counter.update(tags)

        # 获取偏好度最高的前3个品类
        top_categories = [cat for cat, _ in category_counter.most_common(3)]

        if not top_categories:
            return []

        # 查询这些品类的热门商品
        candidates = Product.query.filter(
            Product.category_id.in_(top_categories),
            Product.status == 'active'
        ).order_by(
            db.desc(Product.sales),
            db.desc(Product.rating)
        ).limit(limit * 2).all()

        recommendations = []
        seen_products = set(b.product_id for b in recent_behaviors)

        for product in candidates:
            if product.id not in seen_products:
                # 计算匹配度得分
                score = 0
                if product.category_id in top_categories:
                    score += category_counter[product.category_id] * 0.5

                if product.tags:
                    for tag in product.tags.split(','):
                        if tag in tag_counter:
                            score += tag_counter[tag] * 0.3

                recommendations.append({
                    'product': product,
                    'score': score,
                    'reason': f'根据您的浏览偏好推荐'
                })

        # 按得分排序
        recommendations.sort(key=lambda x: x['score'], reverse=True)

        return recommendations[:limit]

    def _popularity_based_recommendation(self, limit):
        """
        基于热度的推荐
        推荐当前最热门的商品
        """
        # 获取最近7天的热销商品
        seven_days_ago = datetime.utcnow() - timedelta(days=7)

        # 统计最近销量
        hot_products = db.session.query(
            Product.id,
            db.func.sum(OrderItem.quantity).label('recent_sales')
        ).join(
            OrderItem, Product.id == OrderItem.product_id
        ).join(
            Order, OrderItem.order_id == Order.id
        ).filter(
            Order.created_at >= seven_days_ago,
            Product.status == 'active'
        ).group_by(
            Product.id
        ).order_by(
            db.desc('recent_sales')
        ).limit(limit).all()

        recommendations = []
        for product_id, recent_sales in hot_products:
            product = Product.query.get(product_id)
            if product:
                recommendations.append({
                    'product': product,
                    'score': recent_sales * 0.5,
                    'reason': '本周热销商品'
                })

        return recommendations

    def _personalized_recommendation(self, user_id, limit):
        """
        个性化推荐
        基于用户的历史购买行为和评价
        """
        # 获取用户的购买历史
        purchased_orders = db.session.query(Order).filter_by(
            buyer_id=user_id,
            status='completed'
        ).all()

        if not purchased_orders:
            return []

        # 获取购买过的商品
        purchased_product_ids = set()
        for order in purchased_orders:
            for item in order.items:
                purchased_product_ids.add(item.product_id)

        # 基于购买过的商品推荐同类商品
        purchased_products = Product.query.filter(
            Product.id.in_(purchased_product_ids)
        ).all()

        category_ids = set(p.category_id for p in purchased_products)

        # 推荐同品类但未购买的商品
        candidates = Product.query.filter(
            Product.category_id.in_(category_ids),
            ~Product.id.in_(purchased_product_ids),
            Product.status == 'active'
        ).order_by(
            db.desc(Product.rating),
            db.desc(Product.sales)
        ).limit(limit).all()

        recommendations = []
        for product in candidates:
            recommendations.append({
                'product': product,
                'score': product.rating * 10 + product.sales * 0.1,
                'reason': '基于您的购买历史推荐'
            })

        return recommendations

    def _merge_recommendations(self, collab_recs, content_recs,
                               pop_recs, personal_recs, limit):
        """
        融合多种推荐结果
        使用加权平均的方式合并
        """
        all_products = {}

        # 整合所有推荐结果
        for rec_list, weight in [
            (collab_recs, self.weights['collaborative']),
            (content_recs, self.weights['content_based']),
            (pop_recs, self.weights['popularity']),
            (personal_recs, self.weights['personalized'])
        ]:
            for rec in rec_list:
                product_id = rec['product'].id
                if product_id not in all_products:
                    all_products[product_id] = {
                        'product': rec['product'],
                        'total_score': 0,
                        'reasons': []
                    }
                all_products[product_id]['total_score'] += rec['score'] * weight
                if rec['reason']:
                    all_products[product_id]['reasons'].append(rec['reason'])

        # 按总分排序
        sorted_recs = sorted(
            all_products.values(),
            key=lambda x: x['total_score'],
            reverse=True
        )

        # 格式化输出
        final_recs = []
        for rec in sorted_recs:
            final_recs.append({
                'product': rec['product'],
                'score': rec['total_score'],
                'reason': '; '.join(rec['reasons'][:2])  # 最多显示2个理由
            })

        return final_recs[:limit]

    def _filter_unavailable(self, user_id, recommendations):
        """
        过滤掉已购买和不可用的商品
        """
        # 获取用户已购买的商品ID
        purchased_orders = db.session.query(Order).filter_by(
            buyer_id=user_id,
            status='completed'
        ).all()

        purchased_ids = set()
        for order in purchased_orders:
            for item in order.items:
                purchased_ids.add(item.product_id)

        # 过滤
        filtered = []
        for rec in recommendations:
            product = rec['product']
            if (product.status == 'active' and
                    product.stock > 0 and
                    product.id not in purchased_ids):
                filtered.append(rec)

        return filtered

    def get_similar_products(self, product_id, limit=5):
        """
        获取相似商品
        """
        target_product = Product.query.get(product_id)
        if not target_product:
            return []

        # 查找同品类商品
        similar = Product.query.filter(
            Product.category_id == target_product.category_id,
            Product.id != product_id,
            Product.status == 'active'
        ).order_by(
            db.desc(Product.rating),
            db.desc(Product.sales)
        ).limit(limit).all()

        return similar

    def record_behavior(self, user_id, product_id, behavior_type):
        """
        记录用户行为，用于后续推荐
        """
        try:
            behavior = UserBehavior(
                user_id=user_id,
                product_id=product_id,
                behavior_type=behavior_type
            )
            db.session.add(behavior)
            db.session.commit()
        except Exception as e:
            print(f"记录行为失败: {e}")
            db.session.rollback()

    def update_recommendations(self, user_id):
        """
        更新用户的推荐缓存
        """
        # 清除旧推荐
        Recommendation.query.filter_by(user_id=user_id).delete()

        # 生成新推荐
        recs = self.get_recommendations(user_id, limit=20)

        # 保存推荐
        for rec in recs:
            recommendation = Recommendation(
                user_id=user_id,
                product_id=rec['product'].id,
                score=rec['score'],
                reason=rec['reason']
            )
            db.session.add(recommendation)

        db.session.commit()


# 全局推荐引擎实例
recommender = RecommenderEngine()

