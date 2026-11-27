"""智慧零售 - 多门店演示数据

在 init_data.py 的基础上，为卖家端「智慧经营中心」补齐数据：
1. 每个店铺挂 1 个总店 + 若干分店（不同城市、不同经营表现）
2. 商品在全店库存按门店拆分（StoreStock），保证「各分店之和 == 全店」
3. 补充买家画像（性别 / 年龄 / 会员等级）与更多买家账号
4. 生成近 90 天跨门店订单，让趋势报表 / 环比 / 智能预警 / 买家群像都有真实内容

脚本可重复执行：已生成过门店数据时会直接跳过。
"""
import json
import os
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import func

from app import create_app
from init_data import product_images
from models import (
    Category,
    Order,
    OrderItem,
    Product,
    Review,
    Shop,
    Store,
    StoreStock,
    User,
    UserBehavior,
    UserRole,
    db,
)

# 每个店铺的门店配置
# stock_weight: 库存分摊权重；base: 日均订单基数；trend: 90 天增长斜率（正=增长，负=下滑）
STORE_SEEDS = {
    "数码专营店": [
        {
            "store_name": "中关村旗舰店", "store_code": "SZ001", "store_type": "flagship",
            "city": "北京", "address": "北京市海淀区中关村大街27号", "manager_name": "张伟",
            "phone": "13811110001", "area": 320, "monthly_rent": 68000,
            "business_hours": "09:00-21:00", "stock_weight": 1.6, "base": 1.05, "trend": 0.30,
        },
        {
            "store_name": "朝阳大悦城店", "store_code": "SZ002", "store_type": "branch",
            "city": "北京", "address": "北京市朝阳区朝阳北路101号", "manager_name": "李娜",
            "phone": "13811110002", "area": 180, "monthly_rent": 42000,
            "business_hours": "10:00-22:00", "stock_weight": 1.0, "base": 0.62, "trend": 0.05,
        },
        {
            "store_name": "浦东陆家嘴店", "store_code": "SZ003", "store_type": "branch",
            "city": "上海", "address": "上海市浦东新区陆家嘴环路1000号", "manager_name": "王强",
            "phone": "13811110003", "area": 210, "monthly_rent": 55000,
            "business_hours": "10:00-22:00", "stock_weight": 1.2, "base": 0.75, "trend": -0.25,
        },
        {
            "store_name": "深圳南山店", "store_code": "SZ004", "store_type": "branch",
            "city": "深圳", "address": "广东省深圳市南山区科技园南路8号", "manager_name": "陈晨",
            "phone": "13811110004", "area": 160, "monthly_rent": 48000,
            "business_hours": "10:00-22:00", "stock_weight": 0.8, "base": 0.40, "trend": 0.55,
        },
    ],
    "时尚服饰店": [
        {
            "store_name": "南京西路旗舰店", "store_code": "FS001", "store_type": "flagship",
            "city": "上海", "address": "上海市静安区南京西路1266号", "manager_name": "赵敏",
            "phone": "13822220001", "area": 280, "monthly_rent": 72000,
            "business_hours": "10:00-22:00", "stock_weight": 1.5, "base": 1.20, "trend": 0.10,
        },
        {
            "store_name": "杭州湖滨银泰店", "store_code": "FS002", "store_type": "branch",
            "city": "杭州", "address": "浙江省杭州市上城区延安路588号", "manager_name": "周涛",
            "phone": "13822220002", "area": 150, "monthly_rent": 38000,
            "business_hours": "10:00-22:00", "stock_weight": 1.1, "base": 0.82, "trend": 0.40,
        },
        {
            "store_name": "成都春熙路店", "store_code": "FS003", "store_type": "branch",
            "city": "成都", "address": "四川省成都市锦江区春熙路8号", "manager_name": "刘洋",
            "phone": "13822220003", "area": 170, "monthly_rent": 33000,
            "business_hours": "10:00-23:00", "stock_weight": 0.9, "base": 0.55, "trend": -0.30,
        },
    ],
    "乐活生活馆": [
        {
            "store_name": "天河旗舰店", "store_code": "LH001", "store_type": "flagship",
            "city": "广州", "address": "广东省广州市天河区天河路228号", "manager_name": "孙丽",
            "phone": "13833330001", "area": 240, "monthly_rent": 52000,
            "business_hours": "08:30-22:00", "stock_weight": 1.4, "base": 0.88, "trend": 0.20,
        },
        {
            "store_name": "福田中心店", "store_code": "LH002", "store_type": "branch",
            "city": "深圳", "address": "广东省深圳市福田区福华三路3号", "manager_name": "吴刚",
            "phone": "13833330002", "area": 130, "monthly_rent": 40000,
            "business_hours": "09:00-22:00", "stock_weight": 1.0, "base": 0.50, "trend": -0.15,
        },
        {
            "store_name": "西湖湖滨店", "store_code": "LH003", "store_type": "branch",
            "city": "杭州", "address": "浙江省杭州市西湖区湖滨路29号", "manager_name": "郑雪",
            "phone": "13833330003", "area": 110, "monthly_rent": 30000,
            "business_hours": "09:00-21:30", "stock_weight": 0.8, "base": 0.35, "trend": 0.65,
        },
    ],
}

# 单店模式：青禾农场的门店改为「直营总店 + 产地仓 + 自提点」，
# 门店维度的库存与销售拆分逻辑保持不变。
from seed_farm_data import STORE_SEEDS as FARM_STORE_SEEDS  # noqa: E402

STORE_SEEDS = FARM_STORE_SEEDS

# 买家画像种子：性别 / 年龄段 / 城市，用来生成有区分度的群像
BUYER_TEMPLATES = [
    ("male", 22, "北京", "北京市朝阳区建国路88号"),
    ("female", 26, "上海", "上海市徐汇区淮海中路999号"),
    ("female", 31, "上海", "上海市浦东新区世纪大道100号"),
    ("male", 35, "深圳", "广东省深圳市南山区深南大道10000号"),
    ("male", 28, "深圳", "广东省深圳市福田区深南大道4001号"),
    ("female", 24, "杭州", "浙江省杭州市西湖区文三路90号"),
    ("male", 41, "杭州", "浙江省杭州市滨江区江南大道588号"),
    ("female", 33, "广州", "广东省广州市天河区体育西路103号"),
    ("male", 45, "广州", "广东省广州市越秀区中山五路33号"),
    ("female", 19, "成都", "四川省成都市武侯区天府大道北段1号"),
    ("male", 29, "成都", "四川省成都市高新区天府五街200号"),
    ("female", 38, "南京", "江苏省南京市鼓楼区中山北路1号"),
    ("male", 52, "北京", "北京市海淀区中关村南大街5号"),
    ("female", 27, "武汉", "湖北省武汉市江汉区解放大道688号"),
    ("male", 34, "武汉", "湖北省武汉市洪山区珞喻路1037号"),
    ("female", 23, "西安", "陕西省西安市雁塔区长安中路123号"),
    ("male", 30, "西安", "陕西省西安市高新区科技路50号"),
    ("female", 47, "重庆", "重庆市渝中区解放碑步行街1号"),
    ("male", 26, "重庆", "重庆市江北区观音桥步行街2号"),
    ("female", 36, "苏州", "江苏省苏州市工业园区星海街188号"),
    ("male", 44, "苏州", "江苏省苏州市姑苏区观前街50号"),
    ("female", 21, "天津", "天津市和平区南京路219号"),
    ("male", 32, "天津", "天津市河西区友谊路10号"),
    ("female", 39, "长沙", "湖南省长沙市岳麓区麓山南路2号"),
    ("male", 25, "长沙", "湖南省长沙市芙蓉区五一大道800号"),
    ("female", 55, "郑州", "河南省郑州市金水区花园路39号"),
    ("male", 48, "郑州", "河南省郑州市二七区德化街1号"),
    ("female", 30, "东莞", "广东省东莞市南城区鸿福路1号"),
    ("male", 37, "青岛", "山东省青岛市市南区香港中路10号"),
    ("female", 28, "青岛", "山东省青岛市市北区台东三路20号"),
    ("male", 19, "北京", "北京市昌平区回龙观东大街3号"),
    ("female", 46, "上海", "上海市静安区南京西路1266号"),
    ("male", 33, "深圳", "广东省深圳市罗湖区人民南路1号"),
    ("female", 25, "广州", "广东省广州市海珠区江南大道中1号"),
    ("male", 42, "杭州", "浙江省杭州市拱墅区莫干山路100号"),
    ("female", 20, "成都", "四川省成都市锦江区红星路三段1号"),
    ("male", 53, "南京", "江苏省南京市秦淮区中山东路1号"),
    ("female", 31, "武汉", "湖北省武汉市武昌区中南路1号"),
    ("male", 24, "苏州", "江苏省苏州市虎丘区狮山路1号"),
    ("female", 40, "天津", "天津市南开区卫津路92号"),
]

MEMBER_LEVELS = ["normal", "normal", "normal", "silver", "silver", "gold", "diamond"]

# 门店编号 → 库存分摊权重（跨门店按销量占比分摊时作为无销量商品的兜底权重）
_STORE_WEIGHT = {
    seed["store_code"]: seed["stock_weight"] for seeds in STORE_SEEDS.values() for seed in seeds
}

# 扩展商品目录：让每个店铺覆盖多个品类，
# 品类构成饼图、品类偏好分析才有实际内容（原来每家店只有一个品类）
EXTRA_CATALOG = {
    "数码专营店": [
        ("智能家居", "home", [
            ("智能门锁 Pro", 1299, 780, "a smart fingerprint door lock", "门锁,智能家居,安防"),
            ("扫地机器人 T30", 2699, 1680, "a white robot vacuum cleaner", "扫地机,智能家居,清洁"),
            ("智能音箱 Mini", 399, 190, "a small round fabric smart speaker", "音箱,智能家居,语音"),
            ("智能护眼台灯", 299, 140, "a modern LED desk lamp", "台灯,智能家居,护眼"),
        ]),
        ("数码配件", "laptop", [
            ("65W 氮化镓充电器", 199, 88, "a white compact GaN fast charger", "充电器,配件,快充"),
            ("无线充电底座", 249, 110, "a round wireless charging pad", "无线充电,配件"),
            ("USB-C 八合一拓展坞", 329, 165, "a silver USB-C hub with multiple ports", "拓展坞,配件,办公"),
        ]),
        ("影音娱乐", "laptop", [
            ("便携蓝牙音箱", 599, 300, "a portable bluetooth speaker", "音箱,影音,户外"),
            ("头戴式降噪耳机", 1599, 940, "black over-ear noise cancelling headphones", "耳机,影音,降噪"),
        ]),
    ],
    "时尚服饰店": [
        ("鞋靴箱包", "shirt", [
            ("真皮通勤单肩包", 899, 420, "a brown leather shoulder bag", "箱包,真皮,通勤"),
            ("轻便运动跑鞋", 499, 210, "a pair of white running shoes", "鞋靴,运动,跑鞋"),
            ("马丁靴经典款", 799, 360, "black leather martin boots", "鞋靴,马丁靴"),
        ]),
        ("配饰", "shirt", [
            ("纯银锁骨链", 359, 130, "a delicate silver necklace", "配饰,项链,银饰"),
            ("真皮腰带", 289, 110, "a black leather belt", "配饰,腰带"),
            ("复古方巾", 129, 45, "a silk square scarf with vintage print", "配饰,丝巾"),
        ]),
        ("运动户外", "shirt", [
            ("速干运动T恤", 199, 70, "a gray quick-dry sports t-shirt", "运动,上衣,速干"),
            ("户外冲锋衣", 1099, 520, "a waterproof outdoor jacket", "户外,冲锋衣,防风"),
        ]),
    ],
    "乐活生活馆": [
        ("美妆个护", "home", [
            ("氨基酸洁面乳", 89, 32, "a white facial cleanser bottle", "美妆,洁面,护肤"),
            ("保湿精华液", 259, 110, "a glass bottle of facial serum", "美妆,精华,保湿"),
            ("便携电动牙刷", 199, 78, "an electric toothbrush", "个护,牙刷,口腔"),
        ]),
        ("厨房用品", "food", [
            ("麦饭石不粘锅", 299, 118, "a stone coated frying pan", "厨房,炒锅,不粘"),
            ("陶瓷餐具四件套", 169, 62, "a set of ceramic tableware", "厨房,餐具,陶瓷"),
        ]),
    ],
}

PRODUCT_BLURB = {
    "智能门锁 Pro": "指纹 + 密码 + 人脸多种开锁方式，适合追求安全感的家庭。",
    "扫地机器人 T30": "激光导航全自动清扫，适合上班族解放双手。",
    "智能音箱 Mini": "语音控制全屋家电，入门级智能家居首选。",
    "智能护眼台灯": "无频闪柔光护眼，适合学生与夜间办公。",
    "65W 氮化镓充电器": "体积小巧的氮化镓快充，一个充电器搞定手机和电脑。",
    "无线充电底座": "随放随充，桌面更清爽。",
    "USB-C 八合一拓展坞": "一线连接显示器、U 盘、网线，笔记本办公必备。",
    "便携蓝牙音箱": "小巧便携，户外出游随手带。",
    "头戴式降噪耳机": "深度降噪，长续航头戴式耳机。",
    "真皮通勤单肩包": "头层牛皮通勤包，容量适合日常办公。",
    "轻便运动跑鞋": "缓震轻量跑鞋，适合日常慢跑通勤。",
    "马丁靴经典款": "经典款马丁靴，百搭耐穿。",
    "纯银锁骨链": "925 银细致锁骨链，日常百搭。",
    "真皮腰带": "简约真皮腰带，商务休闲两用。",
    "复古方巾": "复古印花丝巾，提升造型层次。",
    "速干运动T恤": "速干透气面料，运动出汗不粘身。",
    "户外冲锋衣": "防水透湿冲锋衣，适合户外徒步。",
    "氨基酸洁面乳": "温和氨基酸配方，敏感肌可用。",
    "保湿精华液": "高浓度保湿精华，改善干燥暗沉。",
    "便携电动牙刷": "声波震动清洁，出差旅行随身带。",
    "麦饭石不粘锅": "少油不粘，日常炒菜更省心。",
    "陶瓷餐具四件套": "釉下彩陶瓷餐具，日常家用。",
}


def ensure_buyer_profiles():
    """给已有买家补齐画像，并补造更多买家账号。"""
    existing = User.query.filter_by(role=UserRole.BUYER).order_by(User.id).all()
    rng = random.Random(20261017)

    # 已有买家：补性别 / 年龄 / 会员等级
    for index, buyer in enumerate(existing):
        if buyer.gender and buyer.age:
            continue
        gender, age, _city, _addr = BUYER_TEMPLATES[index % len(BUYER_TEMPLATES)]
        buyer.gender = gender
        buyer.age = age
        buyer.member_level = rng.choice(MEMBER_LEVELS)
        if not buyer.address:
            buyer.address = _addr

    created = []
    start_index = len(existing)
    # 买家池已经很大时不再按模板补人，避免账号无意义膨胀
    if start_index < 60:
        for offset, (gender, age, _city, address) in enumerate(BUYER_TEMPLATES):
            username = f"buyer{start_index + offset + 1:02d}"
            if User.query.filter_by(username=username).first():
                continue
            buyer = User(
                username=username,
                email=f"{username}@test.com",
                role=UserRole.BUYER,
                phone=f"139{start_index + offset + 1:08d}",
                address=address,
                gender=gender,
                age=age,
                member_level=rng.choice(MEMBER_LEVELS),
            )
            buyer.set_password("123456")
            db.session.add(buyer)
            created.append(buyer)

    db.session.flush()
    return existing + created


def ensure_stores_and_stocks():
    """建立门店，并把每个商品的库存按权重分摊到各门店。"""
    stores = []
    for shop in Shop.query.order_by(Shop.id).all():
        seeds = STORE_SEEDS.get(shop.shop_name)
        if not seeds:
            continue
        for seed in seeds:
            store = Store.query.filter_by(shop_id=shop.id, store_code=seed["store_code"]).first()
            if not store:
                store = Store(
                    shop_id=shop.id,
                    store_name=seed["store_name"],
                    store_code=seed["store_code"],
                    store_type=seed["store_type"],
                    city=seed["city"],
                    address=seed["address"],
                    manager_name=seed["manager_name"],
                    phone=seed["phone"],
                    area=seed["area"],
                    monthly_rent=seed["monthly_rent"],
                    business_hours=seed["business_hours"],
                    status="active",
                    opened_at=datetime.utcnow() - timedelta(days=random.randint(120, 900)),
                )
                db.session.add(store)
                db.session.flush()
            stores.append((shop, store, seed))

    db.session.flush()

    # 库存分摊：保证同一商品在「各分店库存之和」等于全店库存
    weights = {store.id: seed["stock_weight"] for _shop, store, seed in stores}
    for shop, store, _seed in stores:
        for product in Product.query.filter_by(shop_id=shop.id, status="active").all():
            exists = StoreStock.query.filter_by(store_id=store.id, product_id=product.id).first()
            if exists:
                continue
            siblings = [s for (sp, s, _sd) in stores if sp.id == shop.id]
            weight_sum = sum(weights[s.id] for s in siblings)
            share = weights[store.id] / weight_sum if weight_sum else 0
            stock = int(round(product.stock * share))
            db.session.add(
                StoreStock(
                    store_id=store.id,
                    product_id=product.id,
                    stock=max(stock, 0),
                    sales=0,
                    safety_stock=0,
                )
            )
    db.session.flush()

    # 制造几个「缺货告急」的门店，让智能预警有真实场景
    rng = random.Random(4242)
    all_stocks = StoreStock.query.all()
    for stock_row in rng.sample(all_stocks, min(6, len(all_stocks))):
        stock_row.stock = rng.randint(0, 4)

    return stores


def ensure_store_orders(stores, buyers, days=90):
    """按门店经营画像生成跨 90 天订单，并写入履约门店。

    经营画像：
    - base  日均订单基数
    - trend 增长斜率（正=门店在增长，负=门店在衰退）
    - 周末有明显放量，工作日略低
    """
    if Order.query.count() > 200 or Order.query.filter(Order.order_no.like("%N%")).count() > 0:
        print("订单数据已足够，跳过门店订单生成。")
        return

    rng = random.Random(20261018)
    now = datetime.utcnow()
    weekend_boost = {4: 1.25, 5: 1.45, 6: 1.30}  # 周五六日

    shop_products = {}
    for shop in Shop.query.all():
        shop_products[shop.id] = Product.query.filter_by(
            shop_id=shop.id, status="active"
        ).all()

    created = 0
    for day_offset in range(days, 0, -1):
        day = now - timedelta(days=day_offset)
        progress = (days - day_offset) / days  # 0 → 1 表示时间推进

        for shop, store, seed in stores:
            products = shop_products.get(shop.id) or []
            if not products:
                continue

            rate = seed["base"] * (1 + seed["trend"] * progress) * 1.8
            rate *= weekend_boost.get(day.weekday(), 1.0)
            order_count = max(0, int(rng.gauss(rate, rate * 0.45) + 0.5))
            order_count = min(order_count, 10)

            for _ in range(order_count):
                buyer = rng.choice(buyers)
                chosen = rng.sample(products, rng.randint(1, 2))
                total = 0.0
                rows = []
                for product in chosen:
                    quantity = rng.randint(1, 2)
                    subtotal = round(product.price * quantity, 2)
                    total += subtotal
                    rows.append((product, quantity, subtotal))

                order_time = day.replace(
                    hour=rng.randint(8, 22), minute=rng.randint(0, 59), second=0, microsecond=0
                )

                # 越近的订单越可能还没走完流程
                if day_offset <= 2:
                    status = rng.choice(["pending", "paid", "paid", "shipped"])
                elif day_offset <= 6:
                    status = rng.choice(["paid", "shipped", "shipped", "completed"])
                else:
                    status = "completed"
                if rng.random() < 0.04:
                    status = "cancelled"

                order = Order(
                    order_no=f"ORD{int(order_time.timestamp())}{created:04d}",
                    buyer_id=buyer.id,
                    store_id=store.id,
                    total_amount=round(total, 2),
                    status=status,
                    payment_method=rng.choice(["alipay", "wechat", "card"]),
                    shipping_address=buyer.address,
                    created_at=order_time,
                )
                if status != "pending":
                    order.paid_at = order_time + timedelta(minutes=rng.randint(1, 60))
                if status in ("shipped", "completed"):
                    order.shipped_at = order.paid_at + timedelta(hours=rng.randint(4, 36))
                if status == "completed":
                    order.completed_at = order.shipped_at + timedelta(days=rng.randint(1, 4))

                db.session.add(order)
                db.session.flush()

                for product, quantity, subtotal in rows:
                    db.session.add(
                        OrderItem(
                            order_id=order.id,
                            product_id=product.id,
                            quantity=quantity,
                            price=product.price,
                            subtotal=subtotal,
                        )
                    )
                created += 1

        if day_offset % 10 == 0:
            db.session.commit()

    db.session.commit()
    print(f"已生成订单 {created} 笔。")


def assign_legacy_orders(stores):
    """把历史订单（没有 store_id 的）归到所属店铺的总店，保证门店汇总口径一致。"""
    flagship_map = {}
    for shop, store, seed in stores:
        if seed["store_type"] == "flagship":
            flagship_map[shop.id] = store.id

    fixed = 0
    for order in Order.query.filter(Order.store_id.is_(None)).all():
        for item in order.items:
            product = item.product
            if not product:
                continue
            store_id = flagship_map.get(product.shop_id)
            if store_id:
                order.store_id = store_id
                fixed += 1
            break
    db.session.commit()
    print(f"已将 {fixed} 笔历史订单归属到总店。")


def refresh_store_stock_stats(stores):
    """根据真实订单重算门店销量，并给出安全库存阈值。"""
    now = datetime.utcnow()
    last30 = now - timedelta(days=30)

    sales_map = {}
    for order in Order.query.filter(Order.created_at >= last30).all():
        if not order.store_id:
            continue
        for item in order.items:
            key = (order.store_id, item.product_id)
            sales_map[key] = sales_map.get(key, 0) + item.quantity

    for stock_row in StoreStock.query.all():
        recent = sales_map.get((stock_row.store_id, stock_row.product_id), 0)
        stock_row.sales = recent
        # 安全库存 = 近 30 天日均销量 * 7 天，最低 5 件
        stock_row.safety_stock = max(5, round(recent / 30 * 7))
    db.session.commit()


def ensure_store_behaviors(buyers):
    """给买家补浏览行为，让客户分析有行为数据支撑。"""
    if UserBehavior.query.count() > 500:
        return

    rng = random.Random(909090)
    now = datetime.utcnow()
    products = Product.query.filter_by(status="active").all()
    for buyer in buyers:
        for product in rng.sample(products, min(8, len(products))):
            db.session.add(
                UserBehavior(
                    user_id=buyer.id,
                    product_id=product.id,
                    behavior_type="view",
                    created_at=now - timedelta(days=rng.randint(0, 60), hours=rng.randint(0, 23)),
                )
            )
    db.session.commit()


def ensure_catalog_depth():
    """扩充商品目录，让每家店都有 3 个以上品类。"""
    rng = random.Random(5150)
    created = []

    for shop in Shop.query.order_by(Shop.id).all():
        catalog = EXTRA_CATALOG.get(shop.shop_name)
        if not catalog:
            continue

        for category_name, icon, items in catalog:
            category = Category.query.filter_by(name=category_name).first()
            if not category:
                category = Category(name=category_name, icon=icon)
                db.session.add(category)
                db.session.flush()

            for name, price, cost, subject, tags in items:
                exists = Product.query.filter_by(shop_id=shop.id, name=name).first()
                if exists:
                    continue
                product = Product(
                    shop_id=shop.id,
                    category_id=category.id,
                    name=name,
                    description=PRODUCT_BLURB.get(name, f"{name}，门店热销商品。"),
                    price=price,
                    original_price=round(price * 1.15, 0),
                    cost=cost,
                    stock=rng.randint(40, 160),
                    sales=rng.randint(20, 160),
                    rating=round(rng.uniform(4.3, 4.9), 1),
                    review_count=rng.randint(10, 90),
                    tags=tags,
                    images=json.dumps(product_images(subject), ensure_ascii=False),
                    status="active",
                )
                db.session.add(product)
                created.append(product)

    db.session.commit()
    if created:
        print(f"新增商品 {len(created)} 个，覆盖新的品类。")
    return created


def ensure_store_stocks_for_new_products(products):
    """给新增商品按门店分摊库存。"""
    if not products:
        return
    weights = {}
    for store in Store.query.all():
        weights.setdefault(store.shop_id, []).append(store)

    for product in products:
        siblings = weights.get(product.shop_id) or []
        if not siblings:
            continue
        weight_sum = sum(_STORE_WEIGHT.get(s.store_code, 1.0) for s in siblings)
        for store in siblings:
            exists = StoreStock.query.filter_by(store_id=store.id, product_id=product.id).first()
            if exists:
                continue
            share = _STORE_WEIGHT.get(store.store_code, 1.0) / weight_sum
            db.session.add(
                StoreStock(
                    store_id=store.id,
                    product_id=product.id,
                    stock=max(1, int(round(product.stock * share))),
                )
            )
    db.session.commit()


def rebalance_store_stock(force=False):
    """按真实销售速度重算库存，让智能预警呈现合理的四档分布。

    原始种子库存（几十到几百件）远高于实际销售速度，算出来的周转天数动辄几百天，
    预警会几乎全部落在「正常」。这里按「近 30 天日均销量 × 覆盖天数」重算库存，
    覆盖天数取 4~60 天不等，从而自然产生 紧急补货 / 建议加购 / 建议减购 / 清库存 四档。
    """
    if not force and Product.query.filter(Product.stock < 15, Product.status == "active").count() > 0:
        print("库存已重算过，跳过。")
        return

    rng = random.Random(31337)
    last30 = datetime.utcnow() - timedelta(days=30)

    sales = {}
    for order in Order.query.filter(Order.created_at >= last30, Order.store_id.isnot(None)).all():
        for item in order.items:
            key = (order.store_id, item.product_id)
            sales[key] = sales.get(key, 0) + item.quantity

    cover_options = [4, 6, 8, 10, 12, 15, 20, 25, 32, 45, 60]

    for product in Product.query.filter_by(status="active").all():
        rows = StoreStock.query.filter_by(product_id=product.id).all()
        if not rows:
            continue

        product_recent = sum(sales.get((row.store_id, product.id), 0) for row in rows)
        avg_daily = product_recent / 30

        if avg_daily > 0:
            cover = rng.choice(cover_options)
            target = max(2, int(round(avg_daily * cover)))
        else:
            target = rng.choice([2, 4, 6, 10])  # 无销量：留少量库存，制造清库存场景

        # 按各门店销量占比分摊，没有销量时按门店权重均分
        row_weights = []
        for row in rows:
            row_weights.append(sales.get((row.store_id, product.id), 0))
        if sum(row_weights) == 0:
            row_weights = [_STORE_WEIGHT.get(row.store.store_code, 1.0) for row in rows]
        weight_sum = sum(row_weights) or 1

        allocated = 0
        for index, row in enumerate(rows):
            if index == len(rows) - 1:
                stock = max(1, target - allocated)
            else:
                stock = max(1, int(round(target * row_weights[index] / weight_sum)))
                allocated += stock
            row.stock = stock
            avg = sales.get((row.store_id, product.id), 0) / 30
            row.safety_stock = max(5, round(avg * 7))

    db.session.commit()

    # 同步全店库存 = 各门店库存之和，保证买家端与门店端口径一致
    for product in Product.query.filter_by(status="active").all():
        total = (
            db.session.query(func.sum(StoreStock.stock))
            .filter(StoreStock.product_id == product.id)
            .scalar()
            or 0
        )
        product.stock = int(total)
    db.session.commit()
    print("已按销售速度重算门店库存与全店库存。")


def widen_buyer_pool():
    """扩大买家池，让客户结构呈现真实的长尾分布。

    订单量固定在 800 笔左右，如果只有 43 个买家，人均下单近 20 次，
    复购率会恒为 100%，群像分析失去意义。这里补充买家并把「非演示账号」的
    订单重新分散到更大的客群中，模拟出「少数高频客户 + 大量一次性客户」的结构。
    """
    if User.query.filter_by(role=UserRole.BUYER).count() >= 420:
        return

    rng = random.Random(20261019)
    target_total = 420
    existing = User.query.filter_by(role=UserRole.BUYER).order_by(User.id).all()

    for offset in range(target_total - len(existing)):
        index = len(existing) + offset + 1
        gender, age, _city, address = BUYER_TEMPLATES[offset % len(BUYER_TEMPLATES)]
        username = f"buyer{index:03d}"
        if User.query.filter_by(username=username).first():
            continue
        buyer = User(
            username=username,
            email=f"{username}@test.com",
            role=UserRole.BUYER,
            phone=f"137{index:08d}",
            address=address,
            gender=gender,
            age=age + rng.randint(-3, 3),
            member_level=rng.choice(MEMBER_LEVELS),
        )
        buyer.set_password("123456")
        db.session.add(buyer)
    db.session.commit()

    # 演示账号（buyer1/buyer2/buyer3）的订单保持原样，方便课堂演示
    demo_ids = {
        u.id
        for u in User.query.filter(User.username.in_(["buyer1", "buyer2", "buyer3"])).all()
    }
    reviewed_order_ids = {
        row[0] for row in db.session.query(Review.order_id).filter(Review.order_id.isnot(None)).all()
    }

    all_buyers = [
        u for u in User.query.filter_by(role=UserRole.BUYER).all() if u.id not in demo_ids
    ]
    reassigned = 0
    for order in Order.query.all():
        if order.buyer_id in demo_ids or order.id in reviewed_order_ids:
            continue
        # 70% 的订单重新分配到更大的客群，制造长尾
        if rng.random() < 0.7:
            order.buyer_id = rng.choice(all_buyers).id
            reassigned += 1
    db.session.commit()

    print(f"买家池扩大到 {User.query.filter_by(role=UserRole.BUYER).count()} 人，重新分配订单 {reassigned} 笔。")


def main():
    app = create_app()
    with app.app_context():
        db.create_all()

        if Store.query.count() > 0:
            # 门店已存在时只做增量修复，所有步骤都是幂等的
            new_products = ensure_catalog_depth()
            ensure_store_stocks_for_new_products(new_products)
            rebalance_store_stock()
            widen_buyer_pool()
            print_summary()
            return

        buyers = ensure_buyer_profiles()
        print(f"买家账号总数：{User.query.filter_by(role=UserRole.BUYER).count()}")

        stores = ensure_stores_and_stocks()
        print(f"门店总数：{Store.query.count()}")

        assign_legacy_orders(stores)

        # 先扩充商品目录，再生成订单，保证所有品类都能参与销售
        new_products = ensure_catalog_depth()
        ensure_store_stocks_for_new_products(new_products)

        ensure_store_orders(stores, buyers)
        ensure_store_behaviors(buyers)
        rebalance_store_stock()
        widen_buyer_pool()

        print_summary()


def print_summary():
    print("")
    print("多门店演示数据已就绪：")
    for shop in Shop.query.all():
        stores = Store.query.filter_by(shop_id=shop.id).all()
        names = "、".join(f"{s.store_name}({s.city})" for s in stores)
        product_count = Product.query.filter_by(shop_id=shop.id, status="active").count()
        category_count = (
            db.session.query(func.count(func.distinct(Product.category_id)))
            .filter(Product.shop_id == shop.id, Product.status == "active")
            .scalar()
        )
        print(f"  {shop.shop_name}：{names}")
        print(f"    商品 {product_count} 个 / 覆盖品类 {category_count} 个")
    print(f"  买家总数：{User.query.filter_by(role=UserRole.BUYER).count()}")
    print(f"  订单总数：{Order.query.count()}")


if __name__ == "__main__":
    main()
