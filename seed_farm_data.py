"""青禾农场 - 果蔬农产品演示数据

单卖家单店模式：
- 一家店（青禾农场），店主原本在淘宝经营，现在搬到自己的平台直销
- 门店降级为「直营总店 + 产地仓 + 自提点」，只用于库存与经营分析
- 商品以时令水果、叶菜根茎、菌菇干货、农副加工四类为主

init_data.py 会从这里读取分类、店铺与商品种子。
"""
import json
from datetime import datetime, timedelta

SHOP_SEED = {
    "username": "seller1",
    "email": "seller1@test.com",
    "phone": "13800000001",
    "shop": {
        "shop_name": "青禾农场",
        "description": "余杭径山自有基地直供，凌晨现摘、当天发出。十年淘宝老店，现在把最新鲜的一口留给老客户。",
        "is_verified": True,
    },
}

CATEGORY_SEEDS = [
    {"name": "时令水果", "icon": "apple"},
    {"name": "叶菜根茎", "icon": "leaf"},
    {"name": "菌菇干货", "icon": "experiment"},
    {"name": "农副加工", "icon": "coffee"},
]

# (商品名, 分类, 现价, 原价, 成本, 库存, 累计销量, 单位, 产地, 保鲜天数, 标签, 图片英文主体, 简介)
_PRODUCT_ROWS = [
    ("烟台红富士苹果", "时令水果", 12.8, 16.8, 7.0, 480, 326, "斤", "山东烟台", 20,
     "脆甜多汁,当季现摘,冰糖心", "fresh red fuji apples in a wooden crate",
     "霜降后采摘的冰糖心苹果，果肉细脆、甜度高。冷藏可放三周，切开后不易发绵。"),
    ("赣南脐橙", "时令水果", 9.9, 13.9, 5.5, 520, 288, "斤", "江西赣州", 15,
     "现摘直发,酸甜平衡", "fresh navel oranges in a bamboo basket",
     "赣南红壤种植，皮薄易剥、汁水足。适合直接吃，也适合榨汁给孩子。"),
    ("阳光玫瑰葡萄", "时令水果", 19.9, 26.8, 12.0, 260, 402, "斤", "云南建水", 7,
     "无籽,玫瑰香,高端果", "shiny green shine muscat grapes on a vine",
     "无籽脆甜，带天然玫瑰香。整串剪下冷链发出，收到冷藏两小时口感最佳。"),
    ("丹东红颜草莓", "时令水果", 39.9, 49.9, 26.0, 120, 480, "盒（500g）", "辽宁丹东", 3,
     "奶油香,当天采摘,顺丰冷链", "fresh red strawberries in a paper box",
     "红颜品种，果肉带奶油香。当天采摘装箱，建议收到后两天内吃完。"),
    ("海南贵妃芒", "时令水果", 15.8, 19.9, 9.0, 300, 216, "斤", "海南三亚", 7,
     "树上熟,纤维少", "ripe yellow mangoes in a woven basket",
     "树上自然熟，果核薄、纤维少。收到偏硬可常温放两天再吃。"),
    ("陕西周至猕猴桃", "时令水果", 11.9, 15.9, 6.5, 400, 178, "斤", "陕西周至", 12,
     "徐香品种,维C高", "kiwi fruits in a wooden bowl",
     "徐香猕猴桃，酸甜适口。与苹果同袋催熟两天，捏着微软即可食用。"),
    ("广西沃柑", "时令水果", 8.8, 12.8, 4.8, 600, 352, "斤", "广西南宁", 15,
     "易剥,多汁,家庭装", "fresh mandarin oranges in a crate",
     "皮薄好剥、汁多化渣，是家里常备的口粮果。五斤装更适合一家人。"),
    ("麒麟西瓜", "时令水果", 5.8, 7.9, 3.0, 200, 264, "斤", "宁夏中卫", 10,
     "沙瓤,富硒产地", "whole watermelon on a wooden table",
     "宁夏沙地种植，日照足、糖度高。沙瓤口感，冰镇后风味更好。"),

    ("有机小油菜", "叶菜根茎", 4.5, 6.0, 2.2, 200, 168, "份（400g）", "上海崇明", 3,
     "有机认证,当日采", "fresh baby bok choy bundle",
     "崇明有机基地种植，不打蜡不泡水。清炒、下面都合适。"),
    ("当日现摘上海青", "叶菜根茎", 3.8, 5.0, 1.8, 220, 205, "份（400g）", "浙江杭州", 3,
     "凌晨采摘,本地直送", "fresh shanghai green vegetables bundle",
     "凌晨四点采摘，早上打包。叶片挺括不发黄，是本地人最常买的一把青菜。"),
    ("本地菠菜", "叶菜根茎", 5.2, 6.8, 2.6, 180, 142, "份（400g）", "江苏南通", 3,
     "草酸低,嫩尖", "fresh spinach leaves bundle",
     "只取嫩尖，焯水后凉拌或做汤都不涩。"),
    ("紫皮洋葱", "叶菜根茎", 3.2, 4.5, 1.5, 500, 96, "斤", "甘肃张掖", 30,
     "耐储存,辛香浓", "purple onions in a mesh bag",
     "西北旱地洋葱，辛辣味足、耐存放，炒菜爆香很出味。"),
    ("沙地胡萝卜", "叶菜根茎", 3.5, 4.8, 1.6, 460, 118, "斤", "内蒙古乌兰察布", 25,
     "沙地种植,脆甜", "fresh carrots with green tops",
     "沙土地长大，甜度高、土腥味轻，孩子也爱吃。"),
    ("山东章丘大葱", "叶菜根茎", 4.0, 5.5, 1.8, 380, 88, "斤", "山东章丘", 20,
     "葱白长,味浓", "fresh scallions bundle",
     "章丘大葱葱白长、辛辣适中，葱爆肉、蘸酱都合适。"),
    ("云南小土豆", "叶菜根茎", 3.9, 5.2, 1.7, 420, 132, "斤", "云南昭通", 20,
     "黄心,粉糯", "small yellow potatoes in a basket",
     "黄心小土豆，蒸煮后粉糯，做土豆炖牛肉特别香。"),
    ("甜脆玉米", "叶菜根茎", 6.5, 8.8, 3.2, 240, 236, "份（4根）", "云南西双版纳", 5,
     "水果玉米,可生吃", "fresh sweet corn cobs",
     "水果玉米，粒粒爆汁，可以直接生吃，也可以水煮五分钟。"),

    ("鲜香菇", "菌菇干货", 8.8, 11.8, 4.6, 160, 196, "斤", "福建古田", 5,
     "厚肉,菌盖完整", "fresh shiitake mushrooms on a wooden board",
     "菌盖厚实、香气浓，煎、炒、炖都能提鲜。"),
    ("金针菇", "菌菇干货", 5.5, 7.0, 2.8, 240, 168, "份（300g）", "山东聊城", 6,
     "火锅必备,脆嫩", "enoki mushrooms bundle",
     "根部切净、口感脆嫩，涮火锅、做肥牛卷都合适。"),
    ("白玉菇", "菌菇干货", 6.8, 8.8, 3.5, 200, 124, "份（300g）", "江苏盐城", 6,
     "清甜,少纤维", "white beech mushrooms cluster",
     "味道清甜，适合与青菜同炒，老人孩子都好入口。"),
    ("云南干松茸", "菌菇干货", 168.0, 218.0, 120.0, 60, 76, "盒（100g）", "云南香格里拉", 365,
     "野生,礼盒装,炖汤", "dried matsutake mushrooms in a gift box",
     "香格里拉野生松茸切片低温烘干，泡发后炖鸡汤鲜味极浓。"),
    ("东北黑木耳", "菌菇干货", 32.8, 42.0, 22.0, 180, 152, "袋（250g）", "黑龙江东宁", 365,
     "肉厚,无根,泡发率高", "dried black wood ear mushrooms in a bowl",
     "秋耳肉厚无根，泡发后脆爽，凉拌木耳的首选。"),
    ("茶树菇干", "菌菇干货", 26.8, 34.0, 17.5, 150, 98, "袋（250g）", "江西广昌", 365,
     "煲汤,香气足", "dried tea tree mushrooms in a bowl",
     "干香浓郁，与排骨同炖最出味，是南方家庭的常备干货。"),

    ("农家土蜂蜜", "农副加工", 58.0, 78.0, 36.0, 140, 208, "瓶（500g）", "浙江丽水", 540,
     "成熟蜜,不勾兑,可结晶", "jar of raw wildflower honey with dipper",
     "山区定点蜂场成熟蜜，低温时会自然结晶，属正常现象。"),
    ("手工红薯粉条", "农副加工", 19.8, 26.0, 12.0, 260, 186, "袋（500g）", "河南禹州", 365,
     "纯红薯,久煮不烂", "handmade sweet potato vermicelli noodles bundle",
     "纯红薯淀粉手工漏粉，炖菜、煮火锅久煮不糊。"),
    ("古法腌制萝卜干", "农副加工", 12.8, 16.8, 7.0, 220, 154, "罐（400g）", "四川眉山", 180,
     "下饭,微辣,无防腐剂", "pickled dried radish in a ceramic jar",
     "古法晒制后腌制，脆爽微辣，配粥配面都很下饭。"),
    ("石磨香油", "农副加工", 28.8, 36.0, 18.0, 190, 162, "瓶（450ml）", "山东菏泽", 540,
     "低温石磨,芝麻香浓", "bottle of stone ground sesame oil",
     "低温石磨工艺，香味浓而不冲，凉拌提香效果明显。"),
    ("五常稻花香大米", "农副加工", 49.9, 62.0, 36.0, 320, 412, "袋（5kg）", "黑龙江五常", 365,
     "当季新米,稻花香2号", "premium wuchang rice in a cloth sack",
     "稻花香 2 号当季新米，蒸出来米香明显、口感弹牙。"),
    ("高州桂圆干", "农副加工", 22.8, 29.9, 14.0, 170, 108, "袋（500g）", "广东高州", 365,
     "肉厚核小,泡茶煲汤", "dried longan fruits in a bowl",
     "肉厚核小的石硖桂圆，泡水、煲汤、当零嘴都合适。"),
]


def _build_products():
    products = []
    for index, row in enumerate(_PRODUCT_ROWS):
        (name, category, price, original_price, cost, stock, sales,
         unit, origin, fresh_days, tags, subject, description) = row
        products.append({
            "name": name,
            "category_name": category,
            "description": description,
            "price": price,
            "original_price": original_price,
            "cost": cost,
            "stock": stock,
            "sales": sales,
            "rating": round(4.5 + (index % 5) * 0.1, 1),
            "review_count": 8 + (index * 7) % 40,
            "tags": tags,
            "images": [
                f"https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image"
                f"?prompt={_quote(subject)}&image_size=square",
                f"https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image"
                f"?prompt={_quote('close-up detail photo of ' + subject)}&image_size=square",
            ],
            "unit": unit,
            "origin": origin,
            "fresh_days": fresh_days,
        })
    return products


def _quote(text):
    from urllib.parse import quote
    return quote(text)


SELLER_SEEDS = [
    {
        **{k: SHOP_SEED[k] for k in ("username", "email", "phone", "shop")},
        "products": _build_products(),
    },
]

# 门店：直营总店 + 产地仓 + 两个自提点
STORE_SEEDS = {
    "青禾农场": [
        {
            "store_name": "青禾农场余杭总店", "store_code": "QH001", "store_type": "flagship",
            "city": "杭州", "address": "浙江省杭州市余杭区仓前街道文一西路1500号", "manager_name": "陈禾",
            "phone": "13811110001", "area": 160, "monthly_rent": 26000,
            "business_hours": "07:00-20:00", "stock_weight": 1.5, "base": 1.10, "trend": 0.35,
        },
        {
            "store_name": "径山产地仓", "store_code": "QH002", "store_type": "branch",
            "city": "杭州", "address": "浙江省杭州市余杭区径山镇长乐村青禾基地", "manager_name": "陈立",
            "phone": "13811110002", "area": 420, "monthly_rent": 12000,
            "business_hours": "05:00-18:00", "stock_weight": 1.2, "base": 0.55, "trend": 0.20,
        },
        {
            "store_name": "滨江自提点", "store_code": "QH003", "store_type": "branch",
            "city": "杭州", "address": "浙江省杭州市滨江区江南大道588号", "manager_name": "林小雨",
            "phone": "13811110003", "area": 60, "monthly_rent": 14000,
            "business_hours": "08:00-21:00", "stock_weight": 0.9, "base": 0.62, "trend": 0.15,
        },
        {
            "store_name": "城北自提点", "store_code": "QH004", "store_type": "branch",
            "city": "杭州", "address": "浙江省杭州市拱墅区湖州街66号", "manager_name": "周明",
            "phone": "13811110004", "area": 45, "monthly_rent": 9000,
            "business_hours": "08:00-20:30", "stock_weight": 0.7, "base": 0.38, "trend": -0.10,
        },
    ],
}


def seed_activities():
    """初始化店铺活动与公告（幂等：已存在同名活动则跳过）。"""
    from models import Activity, Product, Shop, db

    shop = Shop.query.filter_by(shop_name="青禾农场").first()
    if not shop:
        return

    now = datetime.utcnow()

    def upsert(title, **fields):
        exists = Activity.query.filter_by(shop_id=shop.id, title=title).first()
        if exists:
            return exists
        activity = Activity(shop_id=shop.id, title=title, status="active", **fields)
        db.session.add(activity)
        db.session.flush()
        return activity

    # 1) 限时特价：挑三款走量果品做尝鲜价
    promo = upsert(
        "当季鲜果 · 限时尝鲜价",
        subtitle="苹果 / 脐橙 / 沃柑 三款走量果，错过等明年",
        activity_type="limited_price",
        description="老客户专属尝鲜价，每人限购 5 斤。活动结束后恢复日常价，库存售完即止。",
        start_at=now - timedelta(days=1),
        end_at=now + timedelta(days=7),
    )
    promo_items = [
        ("烟台红富士苹果", 9.9),
        ("赣南脐橙", 7.9),
        ("广西沃柑", 6.8),
    ]
    rows = []
    for product_name, promo_price in promo_items:
        product = Product.query.filter_by(shop_id=shop.id, name=product_name).first()
        if not product:
            continue
        product.activity_price = promo_price
        product.activity_start_at = promo.start_at
        product.activity_end_at = promo.end_at
        rows.append({"product_id": product.id, "promo_price": promo_price})
    if rows and not promo.products_json:
        promo.products_json = json.dumps(rows, ensure_ascii=False)

    # 2) 满减：家庭囤货周
    upsert(
        "满 99 减 15 · 家庭囤货周",
        subtitle="凑单更划算，米面油和干货一起带走",
        activity_type="full_reduction",
        description="单笔订单满 99 元立减 15 元，可与限时特价同享，每单限一次。",
        start_at=now - timedelta(days=3),
        end_at=now + timedelta(days=10),
        threshold_amount=99,
        reduce_amount=15,
    )

    # 3) 公告：置顶
    upsert(
        "凌晨现摘 · 当天发出",
        activity_type="notice",
        description="叶菜类为凌晨采摘，上午分拣，下午发出。江浙沪次日达，其他地区 48 小时内到。",
        start_at=now - timedelta(days=30),
        is_pinned=True,
    )
    upsert(
        "微信老客户专享福利",
        activity_type="notice",
        description="下单时在备注里写「朋友圈」，每单随箱附赠一份当季试吃装，长期有效。",
        start_at=now - timedelta(days=20),
    )
    upsert(
        "年末礼盒预定中",
        activity_type="notice",
        description="果园礼盒与干货礼盒开始接受预定，企业团购可开发票，详情请联系客服。",
        start_at=now - timedelta(days=5),
    )


def seed_conversation():
    """初始化一条买家咨询记录，让客服功能开箱就有内容（幂等）。"""
    from models import ChatMessage, Conversation, Shop, User, UserRole, db

    shop = Shop.query.filter_by(shop_name="青禾农场").first()
    if not shop:
        return

    buyer = User.query.filter_by(username="buyer1").first()
    seller = User.query.filter_by(username="seller1").first()
    if not buyer or not seller:
        return

    if Conversation.query.filter_by(shop_id=shop.id, buyer_id=buyer.id).first():
        return

    now = datetime.utcnow()
    conversation = Conversation(
        shop_id=shop.id,
        buyer_id=buyer.id,
        buyer_unread=1,
        seller_unread=0,
        last_message="可以，备注里写自提点就行。",
        last_message_at=now - timedelta(minutes=20),
    )
    db.session.add(conversation)
    db.session.flush()

    rows = [
        ("buyer", buyer.id, "老板，苹果是这两天摘的吗？能放多久？", 60),
        ("seller", seller.id, "是的，霜降后现摘，冷藏能放三周，脆度能保住。", 48),
        ("buyer", buyer.id, "那给我留两箱，周末去自提可以吗？", 30),
        ("seller", seller.id, "可以，备注里写自提点就行。", 20),
    ]
    for role, sender_id, content, minutes_ago in rows:
        db.session.add(
            ChatMessage(
                conversation_id=conversation.id,
                sender_id=sender_id,
                sender_role=role,
                content=content,
                created_at=now - timedelta(minutes=minutes_ago),
            )
        )
