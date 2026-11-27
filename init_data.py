"""
Initialize seed data for the smart retail project.

This script is safe to run multiple times. It only inserts missing records.

说明：
- 商品图片存放的是 AI 生成接口的 URL（外链），前端直接加载，无需上传文件。
- 演示订单 / 评价 / 收藏 / 浏览行为同样只在缺失时插入一次。
"""
import json
import os
import random
import sys
from datetime import datetime, timedelta
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(__file__))

from app import create_app
from models import (
    Category,
    Favorite,
    Order,
    OrderItem,
    Product,
    Review,
    Shop,
    User,
    UserBehavior,
    UserRole,
    db,
)

# AI 图片生成接口：按 prompt 生成一张图片，返回图片 URL
IMAGE_API = "https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image"


def img(prompt: str, size: str = "square") -> str:
    return f"{IMAGE_API}?prompt={quote(prompt)}&image_size={size}"


def product_images(subject: str):
    """给一个商品生成 2 张图（主图 + 细节图），用于详情页轮播。"""
    base = "clean white background, studio lighting, ecommerce product photo"
    return [
        img(f"professional product photo of {subject}, {base}"),
        img(f"close-up detail product photo of {subject}, {base}"),
    ]


CATEGORY_SEEDS = [
    {"name": "电子产品", "icon": "laptop"},
    {"name": "服饰", "icon": "shirt"},
    {"name": "食品", "icon": "food"},
    {"name": "家居", "icon": "home"},
    {"name": "图书", "icon": "book"},
]

SELLER_SEEDS = [
    {
        "username": "seller1",
        "email": "seller1@test.com",
        "phone": "13800000001",
        "shop": {
            "shop_name": "数码专营店",
            "description": "专业销售手机、电脑、耳机等数码产品。",
            "is_verified": True,
        },
        "products": [
            {
                "name": "iPhone 15 Pro",
                "category_name": "电子产品",
                "description": "苹果旗舰手机，A17 Pro 芯片，钛金属机身，适合日常拍照与高性能使用。",
                "price": 7999,
                "original_price": 8999,
                "cost": 6500,
                "stock": 100,
                "sales": 250,
                "rating": 4.8,
                "review_count": 128,
                "tags": "手机,苹果,5G",
                "images": product_images("a modern black flagship smartphone"),
            },
            {
                "name": "MacBook Pro 14",
                "category_name": "电子产品",
                "description": "高性能轻薄笔记本，M3 芯片，适合办公、剪辑和创作。",
                "price": 14999,
                "original_price": 16999,
                "cost": 12000,
                "stock": 50,
                "sales": 89,
                "rating": 4.9,
                "review_count": 56,
                "tags": "笔记本,苹果,办公",
                "images": product_images("a silver aluminum laptop, open screen"),
            },
            {
                "name": "AirPods Pro",
                "category_name": "电子产品",
                "description": "主动降噪蓝牙耳机，空间音频，适合通勤和运动。",
                "price": 1899,
                "original_price": 2199,
                "cost": 1200,
                "stock": 200,
                "sales": 500,
                "rating": 4.7,
                "review_count": 234,
                "tags": "耳机,音频,苹果",
                "images": product_images("white wireless earbuds with charging case"),
            },
            {
                "name": "iPad Air 11",
                "category_name": "电子产品",
                "description": "11 英寸全面屏平板，支持手写笔，追剧、笔记、绘画都合适。",
                "price": 4799,
                "original_price": 5299,
                "cost": 3900,
                "stock": 80,
                "sales": 168,
                "rating": 4.7,
                "review_count": 92,
                "tags": "平板,苹果,手写笔",
                "images": product_images("a slim silver tablet with a stylus"),
            },
            {
                "name": "华为 Mate 60 Pro",
                "category_name": "电子产品",
                "description": "旗舰直屏手机，超强影像系统，支持卫星通话。",
                "price": 6999,
                "original_price": 7499,
                "cost": 5600,
                "stock": 60,
                "sales": 143,
                "rating": 4.6,
                "review_count": 77,
                "tags": "手机,华为,影像",
                "images": product_images("a premium gold smartphone with triple camera"),
            },
            {
                "name": "Apple Watch Series 9",
                "category_name": "电子产品",
                "description": "全天候健康监测，运动记录，来电消息随时查看。",
                "price": 2999,
                "original_price": 3299,
                "cost": 2300,
                "stock": 90,
                "sales": 210,
                "rating": 4.5,
                "review_count": 118,
                "tags": "手表,苹果,运动",
                "images": product_images("a smartwatch with black sport band"),
            },
            {
                "name": "机械键盘 87 键",
                "category_name": "电子产品",
                "description": "热插拔轴体，冰蓝背光，办公码字与游戏都顺手。",
                "price": 399,
                "original_price": 499,
                "cost": 220,
                "stock": 300,
                "sales": 420,
                "rating": 4.4,
                "review_count": 205,
                "tags": "键盘,外设,机械",
                "images": product_images("a mechanical keyboard with blue backlight"),
            },
            {
                "name": "27 英寸 2K 显示器",
                "category_name": "电子产品",
                "description": "2K 165Hz 高刷，窄边框，色彩准确，办公游戏两用。",
                "price": 1299,
                "original_price": 1599,
                "cost": 900,
                "stock": 120,
                "sales": 265,
                "rating": 4.5,
                "review_count": 143,
                "tags": "显示器,高刷,办公",
                "images": product_images("a slim bezel-less computer monitor"),
            },
        ],
    },
    {
        "username": "seller2",
        "email": "seller2@test.com",
        "phone": "13800000002",
        "shop": {
            "shop_name": "时尚服饰店",
            "description": "主营休闲服饰、运动鞋与基础穿搭。",
            "is_verified": True,
        },
        "products": [
            {
                "name": "运动跑鞋",
                "category_name": "服饰",
                "description": "轻便缓震，回弹中底，适合日常跑步和训练。",
                "price": 599,
                "original_price": 799,
                "cost": 300,
                "stock": 150,
                "sales": 320,
                "rating": 4.6,
                "review_count": 189,
                "tags": "鞋子,运动,跑步",
                "images": product_images("a modern orange and white running shoe"),
            },
            {
                "name": "纯棉T恤",
                "category_name": "服饰",
                "description": "260g 重磅纯棉，透气柔软，夏季日常百搭。",
                "price": 99,
                "original_price": 149,
                "cost": 40,
                "stock": 500,
                "sales": 1200,
                "rating": 4.5,
                "review_count": 567,
                "tags": "T恤,夏季,休闲",
                "images": product_images("a plain white cotton t-shirt on a hanger"),
            },
            {
                "name": "直筒牛仔裤",
                "category_name": "服饰",
                "description": "微弹面料，显瘦直筒版型，四季都能穿。",
                "price": 269,
                "original_price": 359,
                "cost": 130,
                "stock": 260,
                "sales": 380,
                "rating": 4.4,
                "review_count": 176,
                "tags": "牛仔裤,休闲,显瘦",
                "images": product_images("folded blue denim jeans"),
            },
            {
                "name": "连帽卫衣",
                "category_name": "服饰",
                "description": "加绒加厚，宽松版型，秋冬内搭外穿都合适。",
                "price": 199,
                "original_price": 289,
                "cost": 90,
                "stock": 400,
                "sales": 520,
                "rating": 4.5,
                "review_count": 233,
                "tags": "卫衣,秋冬,oversize",
                "images": product_images("a gray hooded sweatshirt"),
            },
            {
                "name": "防泼水双肩背包",
                "category_name": "服饰",
                "description": "15.6 英寸电脑仓，防泼水面料，通勤出差都够用。",
                "price": 229,
                "original_price": 329,
                "cost": 110,
                "stock": 220,
                "sales": 296,
                "rating": 4.6,
                "review_count": 158,
                "tags": "背包,通勤,防泼水",
                "images": product_images("a black canvas laptop backpack"),
            },
            {
                "name": "纯色棒球帽",
                "category_name": "服饰",
                "description": "可调节后扣，帽型挺括，遮阳百搭。",
                "price": 79,
                "original_price": 129,
                "cost": 30,
                "stock": 600,
                "sales": 640,
                "rating": 4.3,
                "review_count": 121,
                "tags": "帽子,遮阳,百搭",
                "images": product_images("a navy blue baseball cap"),
            },
        ],
    },
    {
        "username": "seller3",
        "email": "seller3@test.com",
        "phone": "13800000003",
        "shop": {
            "shop_name": "乐活生活馆",
            "description": "精选食品、家居与图书，让生活更舒服一点。",
            "is_verified": True,
        },
        "products": [
            {
                "name": "云南小粒咖啡豆 500g",
                "category_name": "食品",
                "description": "中度烘焙，坚果与焦糖风味，手冲意式都适用。",
                "price": 89,
                "original_price": 129,
                "cost": 45,
                "stock": 300,
                "sales": 560,
                "rating": 4.7,
                "review_count": 248,
                "tags": "咖啡,食品,手冲",
                "images": product_images("roasted coffee beans in a kraft paper bag"),
            },
            {
                "name": "每日坚果礼盒 30 包",
                "category_name": "食品",
                "description": "独立小包装，混合坚果与果干，每天一包刚刚好。",
                "price": 69,
                "original_price": 99,
                "cost": 32,
                "stock": 500,
                "sales": 880,
                "rating": 4.6,
                "review_count": 412,
                "tags": "坚果,食品,礼盒",
                "images": product_images("a mixed nuts gift box with small packages"),
            },
            {
                "name": "北欧风落地灯",
                "category_name": "家居",
                "description": "三档色温调节，实木三脚架，客厅卧室氛围感十足。",
                "price": 329,
                "original_price": 459,
                "cost": 160,
                "stock": 120,
                "sales": 178,
                "rating": 4.5,
                "review_count": 96,
                "tags": "灯具,家居,北欧",
                "images": product_images("a nordic style wooden floor lamp"),
            },
            {
                "name": "记忆棉护颈枕头",
                "category_name": "家居",
                "description": "慢回弹记忆棉，贴合颈椎曲线，改善睡眠质量。",
                "price": 159,
                "original_price": 229,
                "cost": 70,
                "stock": 260,
                "sales": 340,
                "rating": 4.6,
                "review_count": 187,
                "tags": "枕头,家居,睡眠",
                "images": product_images("a white memory foam contour pillow"),
            },
            {
                "name": "《深入理解计算机系统》",
                "category_name": "图书",
                "description": "计算机专业经典教材，从底层到系统全面讲透。",
                "price": 128,
                "original_price": 168,
                "cost": 80,
                "stock": 180,
                "sales": 410,
                "rating": 4.9,
                "review_count": 326,
                "tags": "图书,计算机,教材",
                "images": product_images("a thick computer science textbook"),
            },
            {
                "name": "《人类简史》",
                "category_name": "图书",
                "description": "从认知革命讲到科技革命，一本读懂人类文明。",
                "price": 49,
                "original_price": 68,
                "cost": 26,
                "stock": 400,
                "sales": 720,
                "rating": 4.8,
                "review_count": 508,
                "tags": "图书,历史,畅销",
                "images": product_images("a history book with minimalist cover"),
            },
        ],
    },
]

# 项目已改为「青禾农场」果蔬农产品单店模式，分类 / 店铺 / 商品使用专属种子数据
from seed_farm_data import CATEGORY_SEEDS as FARM_CATEGORY_SEEDS
from seed_farm_data import SELLER_SEEDS as FARM_SELLER_SEEDS
from seed_farm_data import seed_activities, seed_conversation

CATEGORY_SEEDS = FARM_CATEGORY_SEEDS
SELLER_SEEDS = FARM_SELLER_SEEDS

BUYER_SEEDS = [
    {
        "username": "buyer1",
        "email": "buyer1@test.com",
        "phone": "13900000001",
        "address": "北京市海淀区中关村大街1号 3号楼 501",
    },
    {
        "username": "buyer2",
        "email": "buyer2@test.com",
        "phone": "13900000002",
        "address": "上海市浦东新区世纪大道100号 2号楼 1202",
    },
    {
        "username": "buyer3",
        "email": "buyer3@test.com",
        "phone": "13900000003",
        "address": "广东省深圳市南山区科技园南路8号 A座 906",
    },
]

REVIEW_TEXTS = [
    "质量很好，物流也快，非常满意！",
    "和描述一致，做工扎实，值得购买。",
    "包装完整，使用体验不错，好评。",
    "性价比很高，会推荐给朋友。",
    "整体还可以，就是发货稍微慢了一点。",
    "用了一周了，表现稳定，满意。",
    "外观好看，手感也不错。",
    "第二次购买了，一如既往地好。",
    "客服态度很好，有问题回复很快。",
]

REMARKS = [None, None, None, "尽快发货", "工作日送达", "不要放快递柜", "需要发票"]


def ensure_admin():
    admin = User.query.filter_by(username="admin").first()
    if admin:
        return admin

    admin = User(
        username="admin",
        email="admin@retail.com",
        role=UserRole.ADMIN,
        phone="13800000000",
    )
    admin.set_password("admin123")
    db.session.add(admin)
    db.session.flush()
    return admin


def ensure_categories():
    categories = {}
    for seed in CATEGORY_SEEDS:
        category = Category.query.filter_by(name=seed["name"]).first()
        if not category:
            category = Category(name=seed["name"], icon=seed["icon"])
            db.session.add(category)
            db.session.flush()
        categories[seed["name"]] = category
    return categories


def ensure_seller(seed, categories):
    seller = User.query.filter_by(username=seed["username"]).first()
    if not seller:
        seller = User(
            username=seed["username"],
            email=seed["email"],
            role=UserRole.SELLER,
            phone=seed["phone"],
        )
        seller.set_password("123456")
        db.session.add(seller)
        db.session.flush()

    shop = Shop.query.filter_by(owner_id=seller.id).first()
    if not shop:
        shop = Shop(
            owner_id=seller.id,
            shop_name=seed["shop"]["shop_name"],
            description=seed["shop"]["description"],
            is_verified=seed["shop"]["is_verified"],
        )
        db.session.add(shop)
        db.session.flush()

    for product_seed in seed["products"]:
        category = categories[product_seed["category_name"]]
        product = Product.query.filter_by(shop_id=shop.id, name=product_seed["name"]).first()

        if product:
            # 老数据补齐图片（之前种子没写 images，显示成占位图）
            if not product.images or product.images in ("[]", ""):
                product.images = json.dumps(product_seed["images"], ensure_ascii=False)
            continue

        product = Product(
            shop_id=shop.id,
            category_id=category.id,
            name=product_seed["name"],
            description=product_seed["description"],
            price=product_seed["price"],
            original_price=product_seed["original_price"],
            cost=product_seed["cost"],
            stock=product_seed["stock"],
            sales=product_seed["sales"],
            rating=product_seed["rating"],
            review_count=product_seed["review_count"],
            tags=product_seed["tags"],
            images=json.dumps(product_seed["images"], ensure_ascii=False),
            unit=product_seed.get("unit"),
            origin=product_seed.get("origin"),
            fresh_days=product_seed.get("fresh_days"),
        )
        db.session.add(product)


def ensure_buyers():
    buyers = []
    for seed in BUYER_SEEDS:
        buyer = User.query.filter_by(username=seed["username"]).first()
        if not buyer:
            buyer = User(
                username=seed["username"],
                email=seed["email"],
                role=UserRole.BUYER,
                phone=seed["phone"],
                address=seed["address"],
            )
            buyer.set_password("123456")
            db.session.add(buyer)
            db.session.flush()
        buyers.append(buyer)
    return buyers


def ensure_demo_orders():
    """生成约 30 笔演示订单，覆盖各种状态，分摊在最近 45 天。"""
    if Order.query.count() > 0:
        print("Orders already exist, skip demo orders.")
        return

    buyers = User.query.filter_by(role=UserRole.BUYER).order_by(User.id).all()
    products = Product.query.filter_by(status="active").order_by(Product.id).all()
    if not buyers or not products:
        return

    rng = random.Random(20261016)
    now = datetime.utcnow()
    # 16 已完成 / 4 待收货 / 4 待发货 / 4 待支付 / 2 已取消
    status_pool = (
        ["completed"] * 16 + ["shipped"] * 4 + ["paid"] * 4 + ["pending"] * 4 + ["cancelled"] * 2
    )

    for i in range(30):
        buyer = buyers[i % len(buyers)]
        order_time = now - timedelta(
            days=rng.randint(0, 44), hours=rng.randint(0, 20), minutes=rng.randint(0, 59)
        )
        chosen = rng.sample(products, rng.randint(1, 3))

        total = 0.0
        item_rows = []
        for product in chosen:
            quantity = rng.randint(1, 2)
            subtotal = round(product.price * quantity, 2)
            total += subtotal
            item_rows.append((product, quantity, subtotal))

        status = status_pool[i]
        order = Order(
            order_no=f"ORD{int(order_time.timestamp())}{1000 + i}",
            buyer_id=buyer.id,
            total_amount=round(total, 2),
            status=status,
            payment_method=rng.choice(["alipay", "wechat", "card"]),
            shipping_address=buyer.address,
            remark=rng.choice(REMARKS),
            created_at=order_time,
        )
        if status != "pending":
            order.paid_at = order_time + timedelta(minutes=rng.randint(1, 90))
        if status in ("shipped", "completed"):
            order.shipped_at = order.paid_at + timedelta(hours=rng.randint(6, 48))
        if status == "completed":
            order.completed_at = order.shipped_at + timedelta(days=rng.randint(1, 5))

        db.session.add(order)
        db.session.flush()

        for product, quantity, subtotal in item_rows:
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=quantity,
                    price=product.price,
                    subtotal=subtotal,
                )
            )

    db.session.flush()


def ensure_demo_reviews():
    """已完成订单自动带评价，并补齐每个商品的评价数量。"""
    if Review.query.count() > 0:
        print("Reviews already exist, skip demo reviews.")
        return

    rng = random.Random(778899)
    buyers = User.query.filter_by(role=UserRole.BUYER).order_by(User.id).all()
    products = Product.query.filter_by(status="active").order_by(Product.id).all()

    # 1) 已完成订单里的商品，85% 概率留下评价
    for order in Order.query.filter_by(status="completed").all():
        for item in order.items:
            if rng.random() < 0.85:
                db.session.add(
                    Review(
                        user_id=order.buyer_id,
                        product_id=item.product_id,
                        order_id=order.id,
                        rating=rng.choice([5, 5, 5, 4, 4, 3]),
                        content=rng.choice(REVIEW_TEXTS),
                        created_at=order.completed_at + timedelta(days=rng.randint(0, 3)),
                    )
                )
    db.session.flush()

    # 2) 补齐每个商品的评价，保证详情页有内容
    now = datetime.utcnow()
    for product in products:
        target = 8 + (product.id % 6)
        while Review.query.filter_by(product_id=product.id).count() < target:
            db.session.add(
                Review(
                    user_id=rng.choice(buyers).id,
                    product_id=product.id,
                    order_id=None,
                    rating=rng.choice([5, 5, 5, 4, 4, 3]),
                    content=rng.choice(REVIEW_TEXTS),
                    created_at=now - timedelta(days=rng.randint(1, 60)),
                )
            )
            db.session.flush()

    db.session.flush()


def ensure_demo_favorites():
    if Favorite.query.count() > 0:
        return

    rng = random.Random(556677)
    buyers = User.query.filter_by(role=UserRole.BUYER).order_by(User.id).all()
    products = Product.query.filter_by(status="active").order_by(Product.id).all()

    for buyer in buyers:
        for product in rng.sample(products, 3):
            db.session.add(Favorite(user_id=buyer.id, product_id=product.id))


def ensure_demo_behaviors():
    """补充浏览 / 收藏 / 购买行为，推荐引擎依赖这些数据。"""
    if UserBehavior.query.count() > 0:
        return

    rng = random.Random(334455)
    buyers = User.query.filter_by(role=UserRole.BUYER).order_by(User.id).all()
    products = Product.query.filter_by(status="active").order_by(Product.id).all()
    now = datetime.utcnow()

    for buyer in buyers:
        # 每个买家浏览 12 个商品
        for product in rng.sample(products, min(12, len(products))):
            db.session.add(
                UserBehavior(
                    user_id=buyer.id,
                    product_id=product.id,
                    behavior_type="view",
                    created_at=now - timedelta(days=rng.randint(0, 30), hours=rng.randint(0, 23)),
                )
            )
        # 收藏行为
        for favorite in Favorite.query.filter_by(user_id=buyer.id).all():
            db.session.add(
                UserBehavior(
                    user_id=buyer.id,
                    product_id=favorite.product_id,
                    behavior_type="collect",
                    created_at=now - timedelta(days=rng.randint(0, 30)),
                )
            )

    # 购买行为
    for order in Order.query.filter_by(status="completed").all():
        for item in order.items:
            db.session.add(
                UserBehavior(
                    user_id=order.buyer_id,
                    product_id=item.product_id,
                    behavior_type="purchase",
                    created_at=order.created_at,
                )
            )


def sync_product_stats():
    """用真实评价数据校准商品的评分与评价数。"""
    for product in Product.query.filter_by(status="active").all():
        reviews = Review.query.filter_by(product_id=product.id).all()
        if not reviews:
            continue
        product.review_count = len(reviews)
        product.rating = round(sum(r.rating for r in reviews) / len(reviews), 1)


def ensure_risk_demo_buyer():
    """生成一个高风险买家（buyer5），用于演示恶意 / 胡乱评价检测。"""
    buyer = User.query.filter_by(username="buyer5").first()
    if buyer and Review.query.filter_by(user_id=buyer.id).count() > 0:
        return

    if not buyer:
        buyer = User(
            username="buyer5",
            email="buyer5@test.com",
            role=UserRole.BUYER,
            phone="13900000005",
            address="浙江省杭州市西湖区文三路 100 号 5 幢 302",
        )
        buyer.set_password("123456")
        buyer.created_at = datetime.utcnow() - timedelta(days=2)
        db.session.add(buyer)
        db.session.flush()

    products = Product.query.filter_by(status="active").order_by(Product.id).limit(4).all()
    if len(products) < 4:
        return

    now = datetime.utcnow()
    # 1 条恶意差评 + 2 条随意差评 + 1 条正常好评，全部集中在 24 小时内
    demo_reviews = [
        (products[0], 1, "差"),
        (products[1], 2, ""),
        (products[2], 2, "一般般吧"),
        (products[3], 5, "还行"),
    ]
    for index, (product, rating, content) in enumerate(demo_reviews):
        exists = Review.query.filter_by(user_id=buyer.id, product_id=product.id).first()
        if exists:
            continue
        db.session.add(
            Review(
                user_id=buyer.id,
                product_id=product.id,
                order_id=None,
                rating=rating,
                content=content,
                created_at=now - timedelta(hours=1.5 * (len(demo_reviews) - index)),
            )
        )
    db.session.commit()


def print_summary():
    print("Seed data is ready.")
    print(f"Users: {User.query.count()}")
    print(f"Shops: {Shop.query.count()}")
    print(f"Categories: {Category.query.count()}")
    print(f"Products: {Product.query.count()}")
    print(f"Orders: {Order.query.count()}")
    print(f"Reviews: {Review.query.count()}")
    print(f"Favorites: {Favorite.query.count()}")
    print("")
    print("Accounts:")
    print("  admin   / admin123")
    print("  seller1 / 123456  （青禾农场店主）")
    print("  buyer1  / 123456")
    print("  buyer2  / 123456")
    print("  buyer3  / 123456")
    print("  buyer5  / 123456  （高风险评价演示账号）")


def init_test_data():
    app = create_app()

    with app.app_context():
        db.create_all()
        ensure_admin()
        categories = ensure_categories()

        for seller_seed in SELLER_SEEDS:
            ensure_seller(seller_seed, categories)

        seed_activities()
        seed_conversation()

        buyers = ensure_buyers()
        db.session.commit()

        ensure_demo_orders()
        db.session.commit()

        ensure_demo_reviews()
        ensure_demo_favorites()
        ensure_demo_behaviors()
        ensure_risk_demo_buyer()
        db.session.commit()

        sync_product_stats()
        db.session.commit()

        print_summary()
        print(f"Buyers: {', '.join(b.username for b in buyers)}")


if __name__ == "__main__":
    init_test_data()
