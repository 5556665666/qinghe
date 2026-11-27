from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from enum import Enum
from sqlalchemy import Date, cast, func
import json

db = SQLAlchemy()


def effective_price(product, now=None):
    """商品当前有效售价。

    若商品处于限时特价窗口内，返回活动价；否则返回日常价。
    订单结算、购物车展示、商品详情都走这里，保证口径一致。
    """
    now = now or datetime.utcnow()
    promo = getattr(product, "activity_price", None)
    start = getattr(product, "activity_start_at", None)
    end = getattr(product, "activity_end_at", None)
    if promo and start and end and start <= now <= end:
        return float(promo)
    return float(product.price or 0)


def date_bucket(column):
    """按天分组的表达式。

    SQL Server 用 CAST(col AS DATE)，SQLite 没有 DATE 类型，改用 date() 函数，
    两者结果都是 'YYYY-MM-DD'，保证报表在两种数据库下都能正常聚合。
    """
    if db.engine.dialect.name == "sqlite":
        return func.date(column)
    return cast(column, Date)


def week_bucket(column):
    """按周分组的表达式，输出 'YYYY-W周' 形式的字符串。

    SQLite 用 strftime('%Y-%W')，SQL Server 用 DATEPART(year/week) 拼接，
    避免 DATEPART 在 SQLite 下直接报错。
    """
    if db.engine.dialect.name == "sqlite":
        return func.strftime("%Y-W%W", column)
    return func.concat(
        func.cast(func.datepart("year", column), db.String),
        "-W",
        func.right(func.concat("0", func.cast(func.datepart("week", column), db.String)), 2),
    )


class UserRole(Enum):
    """用户角色枚举"""
    ADMIN = 'admin'
    BUYER = 'buyer'
    SELLER = 'seller'


class User(db.Model):
    """用户模型"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    # 支付密码：与登录密码分开保存，提交订单支付时单独校验（演示环境统一初始为 123456）
    pay_password_hash = db.Column(db.String(256))
    role = db.Column(db.Enum(UserRole), nullable=False, default=UserRole.BUYER)
    phone = db.Column(db.String(20))
    nickname = db.Column(db.String(80))
    avatar = db.Column(db.String(255))
    address = db.Column(db.Text)
    # 买家画像字段（用于卖家端的买家群像分析）
    gender = db.Column(db.String(10))  # male / female / unknown
    age = db.Column(db.Integer)
    member_level = db.Column(db.String(20), default='normal')  # normal / silver / gold / diamond
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    orders = db.relationship('Order', backref='buyer', lazy='dynamic')
    cart_items = db.relationship('CartItem', backref='user', lazy='dynamic')
    reviews = db.relationship('Review', backref='user', lazy='dynamic')
    shop = db.relationship('Shop', backref='owner', uselist=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def set_pay_password(self, password):
        self.pay_password_hash = generate_password_hash(password)

    def check_pay_password(self, password):
        """校验支付密码；未设置过支付密码时一律不通过，由路由层提示用户设置。"""
        if not self.pay_password_hash:
            return False
        return check_password_hash(self.pay_password_hash, password)

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'nickname': self.nickname,
            'email': self.email,
            'role': self.role.value,
            'phone': self.phone,
            'avatar': self.avatar,
            'address': self.address,
            'gender': self.gender,
            'age': self.age,
            'member_level': self.member_level,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Shop(db.Model):
    """店铺模型"""
    __tablename__ = 'shops'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    shop_name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    logo = db.Column(db.String(255))
    rating = db.Column(db.Float, default=0.0)
    total_sales = db.Column(db.Integer, default=0)
    is_verified = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # 关系
    products = db.relationship('Product', backref='shop', lazy='dynamic')
    stores = db.relationship('Store', backref='shop', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'owner_id': self.owner_id,
            'shop_name': self.shop_name,
            'description': self.description,
            'logo': self.logo,
            'rating': self.rating,
            'total_sales': self.total_sales,
            'is_verified': self.is_verified,
            'product_count': self.products.count()
        }


class Store(db.Model):
    """门店模型

    一个卖家（Shop）下可以挂多个门店：总店 + 若干分店。
    商品目录仍归 Shop（保证买家端不重复），门店维度只做库存与销售拆分。
    """
    __tablename__ = 'stores'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_id = db.Column(db.Integer, db.ForeignKey('shops.id'), nullable=False, index=True)
    store_name = db.Column(db.String(100), nullable=False)
    store_code = db.Column(db.String(30))  # 门店编号，如 SH001
    store_type = db.Column(db.String(20), default='branch')  # flagship 总店 / branch 分店
    city = db.Column(db.String(50))
    address = db.Column(db.String(200))
    manager_name = db.Column(db.String(50))
    phone = db.Column(db.String(20))
    area = db.Column(db.Float)  # 营业面积（㎡）
    monthly_rent = db.Column(db.Float)  # 月租金
    business_hours = db.Column(db.String(50))
    status = db.Column(db.String(20), default='active')  # active / closed
    opened_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    stocks = db.relationship('StoreStock', backref='store', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'shop_id': self.shop_id,
            'store_name': self.store_name,
            'store_code': self.store_code,
            'store_type': self.store_type,
            'store_type_text': '总店' if self.store_type == 'flagship' else '分店',
            'city': self.city,
            'address': self.address,
            'manager_name': self.manager_name,
            'phone': self.phone,
            'area': self.area,
            'monthly_rent': self.monthly_rent,
            'business_hours': self.business_hours,
            'status': self.status,
            'opened_at': self.opened_at.isoformat() if self.opened_at else None,
        }


class Category(db.Model):
    """商品分类模型"""
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(50), nullable=False, unique=True)
    parent_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    icon = db.Column(db.String(255))
    sort_order = db.Column(db.Integer, default=0)

    # 自引用关系
    children = db.relationship('Category', backref=db.backref('parent', remote_side=[id]))
    products = db.relationship('Product', backref='category', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'parent_id': self.parent_id,
            'icon': self.icon,
            'sort_order': self.sort_order
        }


class Product(db.Model):
    """商品模型"""
    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_id = db.Column(db.Integer, db.ForeignKey('shops.id'), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)
    original_price = db.Column(db.Float)
    cost = db.Column(db.Float)
    stock = db.Column(db.Integer, default=0)
    sales = db.Column(db.Integer, default=0)
    images = db.Column(db.Text)  # JSON格式存储图片URL列表
    status = db.Column(db.String(20), default='active')  # active, inactive, deleted
    rating = db.Column(db.Float, default=0.0)
    review_count = db.Column(db.Integer, default=0)
    tags = db.Column(db.String(500))  # 逗号分隔的标签
    # 生鲜农产品专属字段
    unit = db.Column(db.String(20))  # 计价单位：斤 / 箱 / 份
    origin = db.Column(db.String(100))  # 产地，如「山东烟台」
    fresh_days = db.Column(db.Integer)  # 保鲜期（天），用于详情页提示
    # 限时特价：仅在 activity_start_at ~ activity_end_at 之间生效
    activity_price = db.Column(db.Float)
    activity_start_at = db.Column(db.DateTime)
    activity_end_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    order_items = db.relationship('OrderItem', backref='product', lazy='dynamic')
    reviews = db.relationship('Review', backref='product', lazy='dynamic')
    cart_items = db.relationship('CartItem', backref='product', lazy='dynamic')

    def to_dict(self):
        now = datetime.utcnow()
        active_promo = bool(
            self.activity_price
            and self.activity_start_at
            and self.activity_end_at
            and self.activity_start_at <= now <= self.activity_end_at
        )
        return {
            'id': self.id,
            'shop_id': self.shop_id,
            'shop_name': self.shop.shop_name if self.shop else '',
            'category_id': self.category_id,
            'category_name': self.category.name if self.category else '',
            'name': self.name,
            'description': self.description,
            'price': self.price,
            'original_price': self.original_price,
            'stock': self.stock,
            'sales': self.sales,
            'images': json.loads(self.images) if self.images else [],
            'status': self.status,
            'rating': self.rating,
            'review_count': self.review_count,
            'tags': self.tags.split(',') if self.tags else [],
            'unit': self.unit or '份',
            'origin': self.origin or '',
            'fresh_days': self.fresh_days,
            'activity_price': self.activity_price if active_promo else None,
            'activity_end_at': (
                self.activity_end_at.isoformat()
                if active_promo and self.activity_end_at else None
            ),
            'effective_price': effective_price(self, now),
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class StoreStock(db.Model):
    """门店库存模型

    同一个商品在不同门店有各自的库存与销量，用于门店维度的经营分析。
    Product.stock 仍是全店（Shop）库存合计，保证买家端逻辑不变。
    """
    __tablename__ = 'store_stocks'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    store_id = db.Column(db.Integer, db.ForeignKey('stores.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    stock = db.Column(db.Integer, default=0)
    sales = db.Column(db.Integer, default=0)  # 该门店累计销量
    safety_stock = db.Column(db.Integer, default=0)  # 安全库存阈值

    product = db.relationship('Product', backref='store_stocks')

    __table_args__ = (
        db.UniqueConstraint('store_id', 'product_id', name='unique_store_product_stock'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'store_id': self.store_id,
            'product_id': self.product_id,
            'product_name': self.product.name if self.product else '',
            'stock': self.stock,
            'sales': self.sales,
            'safety_stock': self.safety_stock,
        }


class AlertHandle(db.Model):
    """预警处理记录

    卖家对某商品预警做出的处理动作（补货 / 忽略）。
    同一商品只取最近一条记录判断是否「已处理」：
    记录里的 level 与当前重新算出的预警级别一致，说明情况没变，视为已处理；
    补货后级别回到 normal（库存健康）同样视为处理完成；
    级别变化（例如补货后又卖到缺货）则自动重新进入待处理列表。
    """
    __tablename__ = 'alert_handles'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_id = db.Column(db.Integer, db.ForeignKey('shops.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    store_id = db.Column(db.Integer, db.ForeignKey('stores.id'))  # 补货目标门店，忽略时为空
    level = db.Column(db.String(20))  # 处理时的预警级别
    action = db.Column(db.String(20))  # restock 补货 / ignore 忽略
    quantity = db.Column(db.Integer, default=0)  # 补货数量
    handled_at = db.Column(db.DateTime, default=datetime.utcnow)

    product = db.relationship('Product', backref='alert_handles')
    store = db.relationship('Store')

    def to_dict(self):
        return {
            'id': self.id,
            'product_id': self.product_id,
            'store_id': self.store_id,
            'store_name': self.store.store_name if self.store else '',
            'level': self.level,
            'action': self.action,
            'quantity': self.quantity,
            'handled_at': self.handled_at.isoformat() if self.handled_at else None,
        }


class Activity(db.Model):
    """店铺活动 / 公告

    一家店自己办的活动，三种类型：
    - limited_price：限时特价，商品活动价由 Product.activity_price 承载，本表负责展示
    - full_reduction：满减，满 threshold_amount 减 reduce_amount
    - notice：店铺公告，纯展示，可置顶
    """
    __tablename__ = 'activities'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_id = db.Column(db.Integer, db.ForeignKey('shops.id'), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    subtitle = db.Column(db.String(200))
    cover_image = db.Column(db.String(500))
    activity_type = db.Column(db.String(30), default='notice')  # limited_price / full_reduction / notice
    description = db.Column(db.Text)
    start_at = db.Column(db.DateTime, default=datetime.utcnow)
    end_at = db.Column(db.DateTime)
    threshold_amount = db.Column(db.Float, default=0)  # 满减门槛
    reduce_amount = db.Column(db.Float, default=0)  # 满减金额
    is_pinned = db.Column(db.Boolean, default=False)  # 公告置顶
    status = db.Column(db.String(20), default='active')  # active / offline
    # 限时特价参与的商品：[{"product_id": 1, "promo_price": 9.9}]，用于编辑时回显与换品清理
    products_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    TYPE_TEXT = {
        'limited_price': '限时特价',
        'full_reduction': '满减活动',
        'notice': '店铺公告',
    }

    def is_running(self, now=None):
        now = now or datetime.utcnow()
        if self.status != 'active':
            return False
        if self.start_at and self.start_at > now:
            return False
        if self.end_at and self.end_at < now:
            return False
        return True

    def to_dict(self):
        now = datetime.utcnow()
        return {
            'id': self.id,
            'shop_id': self.shop_id,
            'title': self.title,
            'subtitle': self.subtitle,
            'cover_image': self.cover_image,
            'activity_type': self.activity_type,
            'activity_type_text': self.TYPE_TEXT.get(self.activity_type, '活动'),
            'description': self.description,
            'start_at': self.start_at.isoformat() if self.start_at else None,
            'end_at': self.end_at.isoformat() if self.end_at else None,
            'threshold_amount': self.threshold_amount or 0,
            'reduce_amount': self.reduce_amount or 0,
            'products': json.loads(self.products_json) if self.products_json else [],
            'is_pinned': bool(self.is_pinned),
            'status': self.status,
            'is_running': self.is_running(now),
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class Conversation(db.Model):
    """买家与店铺客服的会话

    一家店对一个买家只保留一条会话，买家每次咨询都进同一个窗口，
    卖家端按会话列出所有买家，形成「卖家客服台」。
    """
    __tablename__ = 'conversations'
    __table_args__ = (
        db.UniqueConstraint('shop_id', 'buyer_id', name='uq_conversation_shop_buyer'),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shop_id = db.Column(db.Integer, db.ForeignKey('shops.id'), nullable=False, index=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    last_message = db.Column(db.String(200))
    last_message_at = db.Column(db.DateTime, default=datetime.utcnow)
    buyer_unread = db.Column(db.Integer, default=0)  # 卖家发来、买家未读
    seller_unread = db.Column(db.Integer, default=0)  # 买家发来、卖家未读
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    buyer = db.relationship('User', foreign_keys=[buyer_id], backref='conversations')
    shop = db.relationship('Shop', backref='conversations')

    def to_dict(self, viewer='buyer'):
        return {
            'id': self.id,
            'shop_id': self.shop_id,
            'shop_name': self.shop.shop_name if self.shop else None,
            'buyer_id': self.buyer_id,
            'buyer_name': (self.buyer.nickname or self.buyer.username) if self.buyer else None,
            'last_message': self.last_message,
            'last_message_at': self.last_message_at.isoformat() if self.last_message_at else None,
            'unread': (self.buyer_unread or 0) if viewer == 'buyer' else (self.seller_unread or 0),
        }


class ChatMessage(db.Model):
    """客服聊天消息（买家端与卖家端共用）"""
    __tablename__ = 'chat_messages'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    conversation_id = db.Column(
        db.Integer, db.ForeignKey('conversations.id'), nullable=False, index=True
    )
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    sender_role = db.Column(db.String(10), nullable=False)  # buyer / seller
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    sender = db.relationship('User', foreign_keys=[sender_id])

    def to_dict(self):
        return {
            'id': self.id,
            'conversation_id': self.conversation_id,
            'sender_id': self.sender_id,
            'sender_role': self.sender_role,
            'sender_name': (
                (self.sender.nickname or self.sender.username) if self.sender else None
            ),
            'content': self.content,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class Order(db.Model):
    """订单模型"""
    __tablename__ = 'orders'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_no = db.Column(db.String(50), unique=True, nullable=False, index=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    store_id = db.Column(db.Integer, db.ForeignKey('stores.id'), index=True)  # 履约门店
    total_amount = db.Column(db.Float, nullable=False)
    discount_amount = db.Column(db.Float, default=0)  # 满减等优惠金额
    activity_title = db.Column(db.String(120))  # 命中的活动名称
    status = db.Column(db.String(20), default='pending')  # pending, paid, shipped, completed, cancelled
    payment_method = db.Column(db.String(50))
    shipping_address = db.Column(db.Text)
    remark = db.Column(db.Text)
    carrier = db.Column(db.String(50))  # 快递公司，如 顺丰速运
    tracking_no = db.Column(db.String(60))  # 运单号
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    paid_at = db.Column(db.DateTime)
    shipped_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)

    # 关系
    items = db.relationship('OrderItem', backref='order', lazy='dynamic')
    store = db.relationship('Store', backref='orders')

    def to_dict(self):
        return {
            'id': self.id,
            'order_no': self.order_no,
            'buyer_id': self.buyer_id,
            'buyer_name': self.buyer.username if self.buyer else '',
            'store_id': self.store_id,
            'store_name': self.store.store_name if self.store else '',
            'total_amount': self.total_amount,
            'discount_amount': self.discount_amount or 0,
            'activity_title': self.activity_title,
            'status': self.status,
            'payment_method': self.payment_method,
            'shipping_address': self.shipping_address,
            'remark': self.remark,
            'carrier': self.carrier,
            'tracking_no': self.tracking_no,
            'item_count': self.items.count(),
            'items': [item.to_dict() for item in self.items],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'paid_at': self.paid_at.isoformat() if self.paid_at else None,
            'shipped_at': self.shipped_at.isoformat() if self.shipped_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }


class OrderTrace(db.Model):
    """订单物流 / 状态轨迹

    每一行就是买家看到的「链路节点」，由系统在状态变更时写入，
    也可以由卖家手动追加（例如到达某分拨中心、派送中）。
    """
    __tablename__ = 'order_traces'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False, index=True)
    node = db.Column(db.String(40), nullable=False)  # 节点名称，如「已到达杭州转运中心」
    description = db.Column(db.String(200))
    location = db.Column(db.String(80))
    operator = db.Column(db.String(20), default='system')  # system / buyer / seller
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    order = db.relationship('Order', backref=db.backref('traces', lazy='dynamic'))

    def to_dict(self):
        return {
            'id': self.id,
            'order_id': self.order_id,
            'node': self.node,
            'description': self.description,
            'location': self.location,
            'operator': self.operator,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class OrderItem(db.Model):
    """订单商品项模型"""
    __tablename__ = 'order_items'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    subtotal = db.Column(db.Float, nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'product_id': self.product_id,
            'product_name': self.product.name if self.product else '',
            'quantity': self.quantity,
            'price': self.price,
            'subtotal': self.subtotal
        }


class CartItem(db.Model):
    """购物车项模型"""
    __tablename__ = 'cart_items'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    selected = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'product_id': self.product_id,
            'product': self.product.to_dict() if self.product else None,
            'quantity': self.quantity,
            'selected': self.selected,
            'subtotal': effective_price(self.product) * self.quantity if self.product else 0
        }


class Review(db.Model):
    """评价模型"""
    __tablename__ = 'reviews'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    rating = db.Column(db.Integer, nullable=False)  # 1-5
    content = db.Column(db.Text)
    images = db.Column(db.Text)  # JSON格式
    is_anonymous = db.Column(db.Boolean, default=False)
    seller_reply = db.Column(db.Text)  # 卖家回复
    replied_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'username': '匿名用户' if self.is_anonymous else (self.user.username if self.user else ''),
            'product_id': self.product_id,
            'product_name': self.product.name if self.product else '',
            'order_id': self.order_id,
            'rating': self.rating,
            'content': self.content,
            'images': json.loads(self.images) if self.images else [],
            'seller_reply': self.seller_reply,
            'replied_at': self.replied_at.isoformat() if self.replied_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class UserBehavior(db.Model):
    """用户行为模型"""
    __tablename__ = 'user_behaviors'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    behavior_type = db.Column(db.String(20), nullable=False)  # view, collect, add_cart, purchase
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    __table_args__ = (
        db.Index('idx_user_product_behavior', 'user_id', 'product_id', 'behavior_type'),
    )


class Recommendation(db.Model):
    """推荐记录模型"""
    __tablename__ = 'recommendations'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    score = db.Column(db.Float, nullable=False)
    reason = db.Column(db.String(200))  # 推荐理由
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'product_id': self.product_id,
            'product': self.product.to_dict() if self.product else None,
            'score': self.score,
            'reason': self.reason
        }


class Favorite(db.Model):
    """收藏夹模型"""
    __tablename__ = 'favorites'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    product = db.relationship('Product', backref='favorites')

    __table_args__ = (
        db.UniqueConstraint('user_id', 'product_id', name='unique_user_product_favorite'),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'product_id': self.product_id,
            'product': self.product.to_dict() if self.product else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

