"""
智慧零售交易系统 - 主应用入口
"""
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from config import Config
from models import db


def create_app():
    """创建Flask应用"""
    app = Flask(__name__)

    # 加载配置
    app.config.from_object(Config)

    # 初始化扩展 - 小程序 H5 预览会使用随机端口，这里放开 /api/* 的跨域来源
    # 前端鉴权使用 Authorization: Bearer Token，不依赖 Cookie，因此无需 credentials
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    db.init_app(app)
    jwt = JWTManager(app)


    # 注册蓝图
    from routes.auth import auth_bp
    from routes.products import products_bp
    from routes.orders import orders_bp
    from routes.cart import cart_bp
    from routes.analytics import analytics_bp
    from routes.reviews import reviews_bp, seller_reviews_bp
    from routes.favorites import favorites_bp
    from routes.seller import seller_bp
    from routes.ai_guide import ai_guide_bp
    from routes.activities import activity_bp, seller_activity_bp
    from routes.chat import chat_bp, seller_chat_bp

    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(products_bp, url_prefix='/api/products')
    app.register_blueprint(orders_bp, url_prefix='/api/orders')
    app.register_blueprint(cart_bp, url_prefix='/api/cart')
    app.register_blueprint(analytics_bp, url_prefix='/api/analytics')
    app.register_blueprint(reviews_bp, url_prefix='/api/reviews')
    app.register_blueprint(seller_reviews_bp, url_prefix='/api/seller/reviews')
    app.register_blueprint(favorites_bp, url_prefix='/api/favorites')
    app.register_blueprint(seller_bp, url_prefix='/api/seller')
    app.register_blueprint(activity_bp, url_prefix='/api/activities')
    app.register_blueprint(seller_activity_bp, url_prefix='/api/seller/activities')
    app.register_blueprint(chat_bp, url_prefix='/api/chat')
    app.register_blueprint(seller_chat_bp, url_prefix='/api/seller/chat')
    app.register_blueprint(ai_guide_bp, url_prefix='/api/ai')

    # 健康检查
    @app.route('/health')
    def health_check():
        return jsonify({'status': 'ok', 'message': '青禾农场生鲜直供系统运行中'}), 200

    # 首页
    @app.route('/')
    def index():
        return jsonify({
            'message': '欢迎使用青禾农场生鲜直供系统 API',
            'version': '1.0.0',
            'endpoints': {
                'auth': '/api/auth',
                'products': '/api/products',
                'orders': '/api/orders',
                'cart': '/api/cart',
                'analytics': '/api/analytics'
            },
            'docs': {
                'login': 'POST /api/auth/login',
                'register': 'POST /api/auth/register',
                'products': 'GET /api/products',
                'orders': 'GET /api/orders'
            }
        }), 200

    # 错误处理
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': '资源不存在'}), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({'error': '服务器内部错误'}), 500

    # 创建数据库表和默认管理员
    with app.app_context():
        db.create_all()

        # 兼容旧库：为已存在的表补充新增列（列已存在时 SQL Server 会报错，忽略即可）
        from models import db as _db

        legacy_columns = [
            ('users', 'nickname', 'VARCHAR(80)'),
            ('users', 'gender', 'VARCHAR(10)'),
            ('users', 'age', 'INT'),
            ('users', 'member_level', 'VARCHAR(20)'),
            ('orders', 'store_id', 'INT'),
            ('users', 'pay_password_hash', 'VARCHAR(256)'),
            # 农产品场景新增字段（老库升级用，列已存在时会报错并忽略）
            ('products', 'unit', 'VARCHAR(20)'),
            ('products', 'origin', 'VARCHAR(100)'),
            ('products', 'fresh_days', 'INT'),
            ('products', 'activity_price', 'FLOAT'),
            ('products', 'activity_start_at', 'DATETIME'),
            ('products', 'activity_end_at', 'DATETIME'),
            ('orders', 'discount_amount', 'FLOAT'),
            ('orders', 'activity_title', 'VARCHAR(120)'),
            # 物流链路与卖家评价回复（老库升级用）
            ('orders', 'carrier', 'VARCHAR(50)'),
            ('orders', 'tracking_no', 'VARCHAR(60)'),
            ('reviews', 'seller_reply', 'TEXT'),
            ('reviews', 'replied_at', 'DATETIME'),
        ]
        for table, column, ddl_type in legacy_columns:
            try:
                _db.session.execute(_db.text(f'ALTER TABLE {table} ADD {column} {ddl_type}'))
                _db.session.commit()
                print(f'已补充字段: {table}.{column}')
            except Exception:
                _db.session.rollback()

        # 导入模型（必须在 app_context 内）
        from models import User, UserRole

        # 补齐支付密码：老账号（以及注册接口创建时未设置的账号）统一初始化为演示密码
        from config import Config as _Config

        pending = User.query.filter(User.pay_password_hash.is_(None)).all()
        for account in pending:
            account.set_pay_password(_Config.DEFAULT_PAY_PASSWORD)
        if pending:
            db.session.commit()
            print(f'已为 {len(pending)} 个账号初始化支付密码')

        # 创建默认管理员账户
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(
                username='admin',
                email='admin@retail.com',
                role=UserRole.ADMIN,
                phone='13800000000'
            )
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print('默认管理员账户已创建: admin / admin123')

    return app


if __name__ == '__main__':
    app = create_app()
    # 端口 5001：Cloud Studio 等云端 IDE 会占用 5000，本地也无需改回
    app.run(debug=True, host='0.0.0.0', port=5001)

