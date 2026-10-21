"""重置商品数据"""
import sys
import os
import random
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))

from app import create_app
from models import db, Product, Category, Shop, User, UserRole, Order, OrderItem, CartItem, Review, Favorite, UserBehavior, Recommendation

app = create_app()
with app.app_context():
    print("[INFO] 正在清空商品数据...")
    # 先删除所有关联表数据（按外键依赖顺序）
    Recommendation.query.delete()
    UserBehavior.query.delete()
    OrderItem.query.delete()
    Order.query.delete()
    CartItem.query.delete()
    Review.query.delete()
    Favorite.query.delete()
    # 删除所有商品（这会同时删除店铺，因为商品依赖店铺）
    Product.query.delete()
    Shop.query.delete()  # 先删除店铺
    Category.query.delete()  # 再删除分类
    db.session.commit()
    print("[SUCCESS] 商品数据已清空")
    
    # 重新创建分类
    print("[INFO] 正在创建新商品数据...")
    
    categories = [
        Category(name='电子产品', icon='laptop'),
        Category(name='手机配件', icon='smartphone'),
        Category(name='电脑办公', icon='monitor'),
        Category(name='家用电器', icon='tv'),
        Category(name='数码配件', icon='headphones'),
        Category(name='智能穿戴', icon='watch'),
        Category(name='影音娱乐', icon='video'),
        Category(name='游戏设备', icon='gamepad'),
    ]
    db.session.add_all(categories)
    db.session.flush()
    
    # 查找所有卖家用户并为他们创建店铺
    sellers = User.query.filter_by(role=UserRole.SELLER).all()
    print(f"[INFO] 找到 {len(sellers)} 个卖家")
    
    if not sellers:
        # 如果没有卖家，创建一个默认店铺用于展示
        shop = Shop(
            owner_id=1,  # 默认使用第一个用户
            shop_name='示例店铺',
            description='欢迎来到示例店铺',
            is_verified=True,
        )
        db.session.add(shop)
        db.session.flush()
        
        # 使用 categories[i].id 来获取实际的分类ID
        products = [
            # 电子产品
            Product(shop_id=shop.id, category_id=categories[0].id, name='iPhone 15 Pro', description='苹果最新旗舰手机，搭载A17 Pro芯片', price=7999, original_price=8999, stock=100, sales=0, rating=4.8, review_count=128, tags='手机,苹果,5G', status='active', images='["https://picsum.photos/seed/iphone15/400/400", "https://picsum.photos/seed/iphone15a/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='MacBook Pro 14', description='苹果笔记本电脑，M3 Pro芯片', price=14999, original_price=16999, stock=50, sales=0, rating=4.9, review_count=56, tags='电脑,苹果,办公', images='["https://picsum.photos/seed/macbook/400/400", "https://picsum.photos/seed/macbooka/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='iPad Pro 12.9', description='苹果平板，M2芯片', price=8499, original_price=9299, stock=80, sales=0, rating=4.7, review_count=89, tags='平板,苹果,创作', images='["https://picsum.photos/seed/ipad/400/400", "https://picsum.photos/seed/ipada/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='Samsung Galaxy S24', description='三星旗舰手机，骁龙8 Gen 3', price=6999, original_price=7699, stock=120, sales=0, rating=4.6, review_count=234, tags='手机,三星,安卓', images='["https://picsum.photos/seed/samsung/400/400", "https://picsum.photos/seed/samsunga/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='华为 Mate 60 Pro', description='华为旗舰手机，麒麟芯片', price=6499, original_price=6999, stock=200, sales=0, rating=4.9, review_count=456, tags='手机,华为,国产', images='["https://picsum.photos/seed/huawei/400/400", "https://picsum.photos/seed/huaweia/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='小米14 Pro', description='小米旗舰手机，骁龙8 Gen 3', price=4999, original_price=5499, stock=300, sales=0, rating=4.5, review_count=678, tags='手机,小米,性价比', images='["https://picsum.photos/seed/xiaomi/400/400", "https://picsum.photos/seed/xiaomia/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='OPPO Find X7', description='OPPO旗舰手机，天玑9300', price=5999, original_price=6499, stock=180, sales=0, rating=4.6, review_count=345, tags='手机,OPPO,影像', images='["https://picsum.photos/seed/oppo/400/400", "https://picsum.photos/seed/oppoa/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[0].id, name='vivo X100 Pro', description='vivo旗舰手机，蔡司影像', price=5499, original_price=5999, stock=150, sales=0, rating=4.7, review_count=223, tags='手机,vivo,蔡司', images='["https://picsum.photos/seed/vivo/400/400", "https://picsum.photos/seed/vivoa/400/400"]'),
            # 手机配件
            Product(shop_id=shop.id, category_id=categories[1].id, name='AirPods Pro 2', description='苹果无线蓝牙耳机', price=1899, original_price=2199, stock=200, sales=0, rating=4.7, review_count=234, tags='耳机,苹果,无线', images='["https://picsum.photos/seed/airpods/400/400", "https://picsum.photos/seed/airpodsa/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[1].id, name='MagSafe充电器', description='苹果磁吸无线充电器', price=329, original_price=399, stock=500, sales=0, rating=4.5, review_count=567, tags='充电器,苹果,无线', images='["https://picsum.photos/seed/magsafe/400/400", "https://picsum.photos/seed/magsafea/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[1].id, name='手机壳 iPhone 15', description='高品质硅胶手机壳', price=59, original_price=89, stock=1000, sales=0, rating=4.4, review_count=890, tags='手机壳,保护套,硅胶', images='["https://picsum.photos/seed/case/400/400", "https://picsum.photos/seed/casea/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[1].id, name='钢化膜 iPhone 15', description='高清钢化玻璃膜', price=29, original_price=49, stock=2000, sales=0, rating=4.3, review_count=1567, tags='钢化膜,保护膜,玻璃', images='["https://picsum.photos/seed/screen/400/400", "https://picsum.photos/seed/screena/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[1].id, name='无线充电板', description='15W快速无线充电', price=129, original_price=169, stock=300, sales=0, rating=4.5, review_count=456, tags='无线充电,快充,通用', images='["https://picsum.photos/seed/wireless/400/400", "https://picsum.photos/seed/wirelessa/400/400"]'),
            # 电脑办公
            Product(shop_id=shop.id, category_id=categories[2].id, name='ThinkPad X1 Carbon', description='联想商务笔记本', price=12999, original_price=14999, stock=40, sales=0, rating=4.8, review_count=34, tags='电脑,联想,商务', images='["https://picsum.photos/seed/thinkpad/400/400", "https://picsum.photos/seed/thinkpada/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[2].id, name='Dell XPS 13', description='戴尔高端笔记本', price=9999, original_price=11999, stock=70, sales=0, rating=4.7, review_count=78, tags='电脑,戴尔,轻薄', images='["https://picsum.photos/seed/dell/400/400", "https://picsum.photos/seed/della/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[2].id, name='Logitech MX Master 3', description='罗技无线鼠标', price=599, original_price=699, stock=300, sales=0, rating=4.9, review_count=345, tags='鼠标,罗技,办公', images='["https://picsum.photos/seed/mouse/400/400", "https://picsum.photos/seed/mousea/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[2].id, name='机械键盘 RGB', description='青轴机械键盘', price=399, original_price=499, stock=200, sales=0, rating=4.6, review_count=234, tags='键盘,机械,RGB', images='["https://picsum.photos/seed/keyboard/400/400", "https://picsum.photos/seed/keyboarda/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[2].id, name='AOC显示器 27寸', description='2K高清显示器', price=1299, original_price=1599, stock=150, sales=0, rating=4.5, review_count=167, tags='显示器,AOC,2K', images='["https://picsum.photos/seed/monitor/400/400", "https://picsum.photos/seed/monitora/400/400"]'),
            # 家用电器
            Product(shop_id=shop.id, category_id=categories[3].id, name='小米电视65寸', description='小米智能电视', price=3499, original_price=3999, stock=150, sales=0, rating=4.6, review_count=156, tags='电视,小米,智能', images='["https://picsum.photos/seed/tv/400/400", "https://picsum.photos/seed/tva/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[3].id, name='格力空调', description='格力变频空调', price=4999, original_price=5499, stock=80, sales=0, rating=4.7, review_count=67, tags='空调,格力,家电', images='["https://picsum.photos/seed/ac/400/400", "https://picsum.photos/seed/aca/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[3].id, name='美的冰箱', description='双开门智能冰箱', price=5999, original_price=6999, stock=60, sales=0, rating=4.6, review_count=45, tags='冰箱,美的,智能', images='["https://picsum.photos/seed/fridge/400/400", "https://picsum.photos/seed/fridgea/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[3].id, name='海尔洗衣机', description='滚筒洗衣机', price=3999, original_price=4499, stock=100, sales=0, rating=4.5, review_count=89, tags='洗衣机,海尔,滚筒', images='["https://picsum.photos/seed/washing/400/400", "https://picsum.photos/seed/washinga/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[3].id, name='九阳豆浆机', description='全自动豆浆机', price=299, original_price=399, stock=400, sales=0, rating=4.4, review_count=345, tags='豆浆机,九阳,厨房', images='["https://picsum.photos/seed/soymilk/400/400", "https://picsum.photos/seed/soymilka/400/400"]'),
            # 数码配件
            Product(shop_id=shop.id, category_id=categories[4].id, name='Anker充电宝', description='大容量移动电源', price=299, original_price=349, stock=400, sales=0, rating=4.8, review_count=789, tags='充电宝,Anker,便携', images='["https://picsum.photos/seed/powerbank/400/400", "https://picsum.photos/seed/powerbanka/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[4].id, name='Ugreen数据线', description='高品质快充数据线', price=49, original_price=69, stock=1000, sales=0, rating=4.6, review_count=1234, tags='数据线,Ugreen,快充', images='["https://picsum.photos/seed/cable/400/400", "https://picsum.photos/seed/cablea/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[4].id, name='SanDisk U盘 128GB', description='高速USB3.0 U盘', price=129, original_price=159, stock=500, sales=0, rating=4.7, review_count=456, tags='U盘,SanDisk,存储', images='["https://picsum.photos/seed/usb/400/400", "https://picsum.photos/seed/usba/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[4].id, name='USB-C转接头', description='多功能转接器', price=79, original_price=99, stock=300, sales=0, rating=4.5, review_count=289, tags='转接头,USB-C,多功能', images='["https://picsum.photos/seed/adapter/400/400", "https://picsum.photos/seed/adaptera/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[4].id, name='读卡器', description='多合一读卡器', price=69, original_price=89, stock=250, sales=0, rating=4.4, review_count=198, tags='读卡器,多合一,SD卡', images='["https://picsum.photos/seed/cardreader/400/400", "https://picsum.photos/seed/cardreadera/400/400"]'),
            # 智能穿戴
            Product(shop_id=shop.id, category_id=categories[5].id, name='Apple Watch Ultra 2', description='苹果运动手表', price=6499, original_price=6999, stock=60, sales=0, rating=4.8, review_count=45, tags='手表,苹果,运动', images='["https://picsum.photos/seed/watch/400/400", "https://picsum.photos/seed/watcha/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[5].id, name='华为手表 GT4', description='华为智能手表', price=1499, original_price=1699, stock=200, sales=0, rating=4.6, review_count=178, tags='手表,华为,智能', images='["https://picsum.photos/seed/huaweiwatch/400/400", "https://picsum.photos/seed/huaweiwatcha/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[5].id, name='小米手环8', description='小米智能手环', price=299, original_price=349, stock=500, sales=0, rating=4.5, review_count=456, tags='手环,小米,运动', images='["https://picsum.photos/seed/bracelet/400/400", "https://picsum.photos/seed/braceleta/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[5].id, name='Amazfit GTS 4', description='华米智能手表', price=999, original_price=1199, stock=150, sales=0, rating=4.4, review_count=123, tags='手表,华米,健康', images='["https://picsum.photos/seed/amazfit/400/400", "https://picsum.photos/seed/amazfita/400/400"]'),
            # 影音娱乐
            Product(shop_id=shop.id, category_id=categories[6].id, name='Sony WH-1000XM5', description='索尼降噪耳机', price=2499, original_price=2999, stock=100, sales=0, rating=4.9, review_count=156, tags='耳机,Sony,降噪', images='["https://picsum.photos/seed/sony/400/400", "https://picsum.photos/seed/sonya/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[6].id, name='Bose QuietComfort', description='Bose降噪耳机', price=2299, original_price=2699, stock=80, sales=0, rating=4.8, review_count=98, tags='耳机,Bose,降噪', images='["https://picsum.photos/seed/bose/400/400", "https://picsum.photos/seed/bosea/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[6].id, name='JBL Flip 6', description='JBL蓝牙音箱', price=899, original_price=1099, stock=200, sales=0, rating=4.6, review_count=234, tags='音箱,JBL,蓝牙', images='["https://picsum.photos/seed/jbl/400/400", "https://picsum.photos/seed/jbla/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[6].id, name='投影仪', description='家用高清投影仪', price=2999, original_price=3499, stock=80, sales=0, rating=4.5, review_count=78, tags='投影仪,家用,高清', images='["https://picsum.photos/seed/projector/400/400", "https://picsum.photos/seed/projectora/400/400"]'),
            # 游戏设备
            Product(shop_id=shop.id, category_id=categories[7].id, name='PlayStation 5', description='索尼游戏机', price=3899, original_price=4299, stock=100, sales=0, rating=4.9, review_count=189, tags='游戏机,PS5,索尼', images='["https://picsum.photos/seed/ps5/400/400", "https://picsum.photos/seed/ps5a/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[7].id, name='Xbox Series X', description='微软游戏机', price=3499, original_price=3999, stock=120, sales=0, rating=4.8, review_count=145, tags='游戏机,Xbox,微软', images='["https://picsum.photos/seed/xbox/400/400", "https://picsum.photos/seed/xboxa/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[7].id, name='Switch OLED', description='任天堂游戏机', price=2599, original_price=2999, stock=150, sales=0, rating=4.7, review_count=234, tags='游戏机,Switch,任天堂', images='["https://picsum.photos/seed/switch/400/400", "https://picsum.photos/seed/switcha/400/400"]'),
            Product(shop_id=shop.id, category_id=categories[7].id, name='游戏手柄', description='无线游戏手柄', price=299, original_price=399, stock=300, sales=0, rating=4.6, review_count=289, tags='手柄,游戏,无线', images='["https://picsum.photos/seed/controller/400/400", "https://picsum.photos/seed/controllera/400/400"]'),
        ]
        db.session.add_all(products)
    else:
        # 为每个卖家创建店铺并添加商品（带初始销量）
        # 商品图片映射 - 使用更匹配商品类型的图片
        product_images = {
            'iPhone 15 Pro': '["https://picsum.photos/seed/iphone/600/600", "https://picsum.photos/seed/applephone/600/600"]',
            'MacBook Pro 14': '["https://picsum.photos/seed/macbookpro/600/600", "https://picsum.photos/seed/applelaptop/600/600"]',
            'Samsung Galaxy S24': '["https://picsum.photos/seed/samsungphone/600/600", "https://picsum.photos/seed/androidphone/600/600"]',
            '华为 Mate 60 Pro': '["https://picsum.photos/seed/huaweiphone/600/600", "https://picsum.photos/seed/chinesephone/600/600"]',
            '小米14 Pro': '["https://picsum.photos/seed/xiaomiphone/600/600", "https://picsum.photos/seed/miui/600/600"]',
            'OPPO Find X7': '["https://picsum.photos/seed/oppophone/600/600", "https://picsum.photos/seed/coloros/600/600"]',
            'vivo X100 Pro': '["https://picsum.photos/seed/vivophone/600/600", "https://picsum.photos/seed/origino/600/600"]',
            'iPad Pro 12.9': '["https://picsum.photos/seed/ipadpro/600/600", "https://picsum.photos/seed/appletablet/600/600"]',
            'AirPods Pro 2': '["https://picsum.photos/seed/airpodspro/600/600", "https://picsum.photos/seed/appleearbuds/600/600"]',
            'MagSafe充电器': '["https://picsum.photos/seed/magsafe/600/600", "https://picsum.photos/seed/wirelesscharger/600/600"]',
            '手机壳 iPhone 15': '["https://picsum.photos/seed/phonecase/600/600", "https://picsum.photos/seed/caseprotector/600/600"]',
            '钢化膜 iPhone 15': '["https://picsum.photos/seed/screenprotector/600/600", "https://picsum.photos/seed/temperedglass/600/600"]',
            '无线充电板': '["https://picsum.photos/seed/wirelesspad/600/600", "https://picsum.photos/seed/chargerpad/600/600"]',
            '蓝牙耳机': '["https://picsum.photos/seed/earbuds/600/600", "https://picsum.photos/seed/wirelessearbuds/600/600"]',
            'ThinkPad X1 Carbon': '["https://picsum.photos/seed/thinkpad/600/600", "https://picsum.photos/seed/businesslaptop/600/600"]',
            'Dell XPS 13': '["https://picsum.photos/seed/dellxps/600/600", "https://picsum.photos/seed/precisionlaptop/600/600"]',
            'Logitech MX Master 3': '["https://picsum.photos/seed/logitechmouse/600/600", "https://picsum.photos/seed/wirelessmouse/600/600"]',
            '机械键盘 RGB': '["https://picsum.photos/seed/mechanicalkeyboard/600/600", "https://picsum.photos/seed/rgbkeyboard/600/600"]',
            'AOC显示器 27寸': '["https://picsum.photos/seed/aocmonitor/600/600", "https://picsum.photos/seed/gamingmonitor/600/600"]',
            '办公椅': '["https://picsum.photos/seed/officechair/600/600", "https://picsum.photos/seed/ergonomicchair/600/600"]',
            '小米电视65寸': '["https://picsum.photos/seed/smarttv/600/600", "https://picsum.photos/seed/midiatv/600/600"]',
            '格力空调': '["https://picsum.photos/seed/airconditioner/600/600", "https://picsum.photos/seed/acunit/600/600"]',
            '美的冰箱': '["https://picsum.photos/seed/refrigerator/600/600", "https://picsum.photos/seed/fridge/600/600"]',
            '海尔洗衣机': '["https://picsum.photos/seed/washingmachine/600/600", "https://picsum.photos/seed/washer/600/600"]',
            '九阳豆浆机': '["https://picsum.photos/seed/soymilkmachine/600/600", "https://picsum.photos/seed/kitchenappliance/600/600"]',
            '扫地机器人': '["https://picsum.photos/seed/robotvacuum/600/600", "https://picsum.photos/seed/cleaningrobot/600/600"]',
            'Anker充电宝': '["https://picsum.photos/seed/powerbank/600/600", "https://picsum.photos/seed/charger/600/600"]',
            'Ugreen数据线': '["https://picsum.photos/seed/usb-cable/600/600", "https://picsum.photos/seed/datacable/600/600"]',
            'SanDisk U盘 128GB': '["https://picsum.photos/seed/flashdrive/600/600", "https://picsum.photos/seed/usbdrive/600/600"]',
            'USB-C转接头': '["https://picsum.photos/seed/adapter/600/600", "https://picsum.photos/seed/usb-c-adapter/600/600"]',
            '读卡器': '["https://picsum.photos/seed/cardreader/600/600", "https://picsum.photos/seed/sdreader/600/600"]',
            'Apple Watch Ultra 2': '["https://picsum.photos/seed/applewatch/600/600", "https://picsum.photos/seed/smartwatch/600/600"]',
            '华为手表 GT4': '["https://picsum.photos/seed/huaweiwatch/600/600", "https://picsum.photos/seed/chinesewatch/600/600"]',
            '小米手环8': '["https://picsum.photos/seed/xiaomiband/600/600", "https://picsum.photos/seed/fitnessband/600/600"]',
            'Amazfit GTS 4': '["https://picsum.photos/seed/amazfit/600/600", "https://picsum.photos/seed/huamismartwatch/600/600"]',
            'Sony WH-1000XM5': '["https://picsum.photos/seed/sonyheadphones/600/600", "https://picsum.photos/seed/noisecancelling/600/600"]',
            'Bose QuietComfort': '["https://picsum.photos/seed/boseheadphones/600/600", "https://picsum.photos/seed/premiumaudio/600/600"]',
            'JBL Flip 6': '["https://picsum.photos/seed/jblspeaker/600/600", "https://picsum.photos/seed/bluetoothspeaker/600/600"]',
            '投影仪': '["https://picsum.photos/seed/projector/600/600", "https://picsum.photos/seed/hometheater/600/600"]',
            'PlayStation 5': '["https://picsum.photos/seed/playstation/600/600", "https://picsum.photos/seed/gamingconsole/600/600"]',
            'Xbox Series X': '["https://picsum.photos/seed/xbox/600/600", "https://picsum.photos/seed/microsoftconsole/600/600"]',
            'Switch OLED': '["https://picsum.photos/seed/nintendoswitch/600/600", "https://picsum.photos/seed/hybridconsole/600/600"]',
            '游戏手柄': '["https://picsum.photos/seed/gamecontroller/600/600", "https://picsum.photos/seed/wirelesscontroller/600/600"]',
        }
        
        all_products_data = [
            # 电子产品 - 热销商品
            {'name': 'iPhone 15 Pro', 'desc': '苹果最新旗舰手机，搭载A17 Pro芯片', 'price': 7999, 'orig': 8999, 'stock': 100, 'sales': 856, 'rating': 4.8, 'tags': '手机,苹果,5G', 'cat': 0},
            {'name': 'MacBook Pro 14', 'desc': '苹果笔记本电脑，M3 Pro芯片', 'price': 14999, 'orig': 16999, 'stock': 50, 'sales': 234, 'rating': 4.9, 'tags': '电脑,苹果,办公', 'cat': 0},
            {'name': 'Samsung Galaxy S24', 'desc': '三星旗舰手机，骁龙8 Gen 3', 'price': 6999, 'orig': 7699, 'stock': 120, 'sales': 567, 'rating': 4.6, 'tags': '手机,三星,安卓', 'cat': 0},
            {'name': '华为 Mate 60 Pro', 'desc': '华为旗舰手机，麒麟芯片', 'price': 6499, 'orig': 6999, 'stock': 200, 'sales': 789, 'rating': 4.9, 'tags': '手机,华为,国产', 'cat': 0},
            {'name': '小米14 Pro', 'desc': '小米旗舰手机，骁龙8 Gen 3', 'price': 4999, 'orig': 5499, 'stock': 300, 'sales': 1234, 'rating': 4.5, 'tags': '手机,小米,性价比', 'cat': 0},
            {'name': 'OPPO Find X7', 'desc': 'OPPO旗舰手机，天玑9300', 'price': 5999, 'orig': 6499, 'stock': 180, 'sales': 456, 'rating': 4.6, 'tags': '手机,OPPO,影像', 'cat': 0},
            {'name': 'vivo X100 Pro', 'desc': 'vivo旗舰手机，蔡司影像', 'price': 5499, 'orig': 5999, 'stock': 150, 'sales': 345, 'rating': 4.7, 'tags': '手机,vivo,蔡司', 'cat': 0},
            {'name': 'iPad Pro 12.9', 'desc': '苹果平板，M2芯片', 'price': 8499, 'orig': 9299, 'stock': 80, 'sales': 189, 'rating': 4.7, 'tags': '平板,苹果,创作', 'cat': 0},
            # 手机配件 - 高频购买
            {'name': 'AirPods Pro 2', 'desc': '苹果无线蓝牙耳机', 'price': 1899, 'orig': 2199, 'stock': 200, 'sales': 1567, 'rating': 4.7, 'tags': '耳机,苹果,无线', 'cat': 1},
            {'name': 'MagSafe充电器', 'desc': '苹果磁吸无线充电器', 'price': 329, 'orig': 399, 'stock': 500, 'sales': 2345, 'rating': 4.5, 'tags': '充电器,苹果,无线', 'cat': 1},
            {'name': '手机壳 iPhone 15', 'desc': '高品质硅胶手机壳', 'price': 59, 'orig': 89, 'stock': 1000, 'sales': 5678, 'rating': 4.4, 'tags': '手机壳,保护套,硅胶', 'cat': 1},
            {'name': '钢化膜 iPhone 15', 'desc': '高清钢化玻璃膜', 'price': 29, 'orig': 49, 'stock': 2000, 'sales': 8901, 'rating': 4.3, 'tags': '钢化膜,保护膜,玻璃', 'cat': 1},
            {'name': '无线充电板', 'desc': '15W快速无线充电', 'price': 129, 'orig': 169, 'stock': 300, 'sales': 1234, 'rating': 4.5, 'tags': '无线充电,快充,通用', 'cat': 1},
            {'name': '蓝牙耳机', 'desc': '高性价比无线耳机', 'price': 99, 'orig': 149, 'stock': 800, 'sales': 3456, 'rating': 4.4, 'tags': '耳机,蓝牙,无线', 'cat': 1},
            # 电脑办公
            {'name': 'ThinkPad X1 Carbon', 'desc': '联想商务笔记本', 'price': 12999, 'orig': 14999, 'stock': 40, 'sales': 89, 'rating': 4.8, 'tags': '电脑,联想,商务', 'cat': 2},
            {'name': 'Dell XPS 13', 'desc': '戴尔高端笔记本', 'price': 9999, 'orig': 11999, 'stock': 70, 'sales': 123, 'rating': 4.7, 'tags': '电脑,戴尔,轻薄', 'cat': 2},
            {'name': 'Logitech MX Master 3', 'desc': '罗技无线鼠标', 'price': 599, 'orig': 699, 'stock': 300, 'sales': 789, 'rating': 4.9, 'tags': '鼠标,罗技,办公', 'cat': 2},
            {'name': '机械键盘 RGB', 'desc': '青轴机械键盘', 'price': 399, 'orig': 499, 'stock': 200, 'sales': 567, 'rating': 4.6, 'tags': '键盘,机械,RGB', 'cat': 2},
            {'name': 'AOC显示器 27寸', 'desc': '2K高清显示器', 'price': 1299, 'orig': 1599, 'stock': 150, 'sales': 234, 'rating': 4.5, 'tags': '显示器,AOC,2K', 'cat': 2},
            {'name': '办公椅', 'desc': '人体工学办公椅', 'price': 899, 'orig': 1199, 'stock': 100, 'sales': 456, 'rating': 4.6, 'tags': '椅子,办公,人体工学', 'cat': 2},
            # 家用电器
            {'name': '小米电视65寸', 'desc': '小米智能电视', 'price': 3499, 'orig': 3999, 'stock': 150, 'sales': 345, 'rating': 4.6, 'tags': '电视,小米,智能', 'cat': 3},
            {'name': '格力空调', 'desc': '格力变频空调', 'price': 4999, 'orig': 5499, 'stock': 80, 'sales': 178, 'rating': 4.7, 'tags': '空调,格力,家电', 'cat': 3},
            {'name': '美的冰箱', 'desc': '双开门智能冰箱', 'price': 5999, 'orig': 6999, 'stock': 60, 'sales': 89, 'rating': 4.6, 'tags': '冰箱,美的,智能', 'cat': 3},
            {'name': '海尔洗衣机', 'desc': '滚筒洗衣机', 'price': 3999, 'orig': 4499, 'stock': 100, 'sales': 156, 'rating': 4.5, 'tags': '洗衣机,海尔,滚筒', 'cat': 3},
            {'name': '九阳豆浆机', 'desc': '全自动豆浆机', 'price': 299, 'orig': 399, 'stock': 400, 'sales': 678, 'rating': 4.4, 'tags': '豆浆机,九阳,厨房', 'cat': 3},
            {'name': '扫地机器人', 'desc': '智能扫地机器人', 'price': 1999, 'orig': 2499, 'stock': 120, 'sales': 234, 'rating': 4.5, 'tags': '扫地机,智能,清洁', 'cat': 3},
            # 数码配件
            {'name': 'Anker充电宝', 'desc': '大容量移动电源', 'price': 299, 'orig': 349, 'stock': 400, 'sales': 1567, 'rating': 4.8, 'tags': '充电宝,Anker,便携', 'cat': 4},
            {'name': 'Ugreen数据线', 'desc': '高品质快充数据线', 'price': 49, 'orig': 69, 'stock': 1000, 'sales': 4567, 'rating': 4.6, 'tags': '数据线,Ugreen,快充', 'cat': 4},
            {'name': 'SanDisk U盘 128GB', 'desc': '高速USB3.0 U盘', 'price': 129, 'orig': 159, 'stock': 500, 'sales': 890, 'rating': 4.7, 'tags': 'U盘,SanDisk,存储', 'cat': 4},
            {'name': 'USB-C转接头', 'desc': '多功能转接器', 'price': 79, 'orig': 99, 'stock': 300, 'sales': 1234, 'rating': 4.5, 'tags': '转接头,USB-C,多功能', 'cat': 4},
            {'name': '读卡器', 'desc': '多合一读卡器', 'price': 69, 'orig': 89, 'stock': 250, 'sales': 567, 'rating': 4.4, 'tags': '读卡器,多合一,SD卡', 'cat': 4},
            # 智能穿戴
            {'name': 'Apple Watch Ultra 2', 'desc': '苹果运动手表', 'price': 6499, 'orig': 6999, 'stock': 60, 'sales': 123, 'rating': 4.8, 'tags': '手表,苹果,运动', 'cat': 5},
            {'name': '华为手表 GT4', 'desc': '华为智能手表', 'price': 1499, 'orig': 1699, 'stock': 200, 'sales': 456, 'rating': 4.6, 'tags': '手表,华为,智能', 'cat': 5},
            {'name': '小米手环8', 'desc': '小米智能手环', 'price': 299, 'orig': 349, 'stock': 500, 'sales': 2345, 'rating': 4.5, 'tags': '手环,小米,运动', 'cat': 5},
            {'name': 'Amazfit GTS 4', 'desc': '华米智能手表', 'price': 999, 'orig': 1199, 'stock': 150, 'sales': 345, 'rating': 4.4, 'tags': '手表,华米,健康', 'cat': 5},
            # 影音娱乐
            {'name': 'Sony WH-1000XM5', 'desc': '索尼降噪耳机', 'price': 2499, 'orig': 2999, 'stock': 100, 'sales': 456, 'rating': 4.9, 'tags': '耳机,Sony,降噪', 'cat': 6},
            {'name': 'Bose QuietComfort', 'desc': 'Bose降噪耳机', 'price': 2299, 'orig': 2699, 'stock': 80, 'sales': 234, 'rating': 4.8, 'tags': '耳机,Bose,降噪', 'cat': 6},
            {'name': 'JBL Flip 6', 'desc': 'JBL蓝牙音箱', 'price': 899, 'orig': 1099, 'stock': 200, 'sales': 567, 'rating': 4.6, 'tags': '音箱,JBL,蓝牙', 'cat': 6},
            {'name': '投影仪', 'desc': '家用高清投影仪', 'price': 2999, 'orig': 3499, 'stock': 80, 'sales': 123, 'rating': 4.5, 'tags': '投影仪,家用,高清', 'cat': 6},
            # 游戏设备
            {'name': 'PlayStation 5', 'desc': '索尼游戏机', 'price': 3899, 'orig': 4299, 'stock': 100, 'sales': 345, 'rating': 4.9, 'tags': '游戏机,PS5,索尼', 'cat': 7},
            {'name': 'Xbox Series X', 'desc': '微软游戏机', 'price': 3499, 'orig': 3999, 'stock': 120, 'sales': 234, 'rating': 4.8, 'tags': '游戏机,Xbox,微软', 'cat': 7},
            {'name': 'Switch OLED', 'desc': '任天堂游戏机', 'price': 2599, 'orig': 2999, 'stock': 150, 'sales': 567, 'rating': 4.7, 'tags': '游戏机,Switch,任天堂', 'cat': 7},
            {'name': '游戏手柄', 'desc': '无线游戏手柄', 'price': 299, 'orig': 399, 'stock': 300, 'sales': 890, 'rating': 4.6, 'tags': '手柄,游戏,无线', 'cat': 7},
        ]
        
        all_products = []
        for i, seller in enumerate(sellers):
            # 为每个卖家创建店铺
            shop = Shop(
                owner_id=seller.id,
                shop_name=f'{seller.username}的店铺',
                description='欢迎来到我的店铺',
                is_verified=True,
            )
            db.session.add(shop)
            db.session.flush()
            
            # 为每个卖家分配一些商品（根据索引分配，确保每个卖家有不同的商品）
            start_idx = i * 15
            for j in range(15):
                idx = (start_idx + j) % len(all_products_data)
                product_data = all_products_data[idx]
                product = Product(
                    shop_id=shop.id,
                    category_id=categories[product_data['cat']].id,
                    name=product_data['name'],
                    description=product_data['desc'],
                    price=product_data['price'],
                    original_price=product_data['orig'],
                    stock=product_data['stock'],
                    sales=product_data['sales'],
                    images=product_images.get(product_data['name'], '[]'),
                    rating=product_data['rating'],
                    review_count=int(product_data['sales'] / 3),
                    tags=product_data['tags'],
                    status='active',
                )
                db.session.add(product)
                all_products.append(product)
        
        db.session.flush()
        
        # 创建历史订单数据（让趋势图有数据）
        print("[INFO] 正在创建历史订单数据...")
        buyers = User.query.filter_by(role=UserRole.BUYER).all()
        
        if buyers:
            order_statuses = ['pending', 'paid', 'shipped', 'delivered', 'cancelled']
            # 为过去30天创建订单
            for day_offset in range(30, 0, -1):
                order_date = datetime.now() - timedelta(days=day_offset)
                # 每天创建5-15个订单
                daily_orders = random.randint(5, 15)
                
                for _ in range(daily_orders):
                    buyer = random.choice(buyers)
                    # 随机选择1-3个商品
                    order_products = random.sample(all_products, random.randint(1, 3))
                    
                    # 计算订单总金额
                    total_amount = 0
                    order_items_data = []
                    for product in order_products:
                        quantity = random.randint(1, 3)
                        subtotal = product.price * quantity
                        total_amount += subtotal
                        order_items_data.append({
                            'product': product,
                            'quantity': quantity,
                            'price': product.price,
                            'subtotal': subtotal
                        })
                    
                    # 随机选择订单状态（大部分已完成）
                    status_weights = [0.05, 0.1, 0.15, 0.65, 0.05]  # pending, paid, shipped, delivered, cancelled
                    status = random.choices(order_statuses, weights=status_weights)[0]
                    
                    # 创建订单
                    order = Order(
                        buyer_id=buyer.id,
                        order_no=f'ORD{order_date.strftime("%Y%m%d")}{random.randint(10000, 99999)}',
                        status=status,
                        total_amount=total_amount,
                        shipping_address=f'测试地址{random.randint(1, 100)}号',
                        payment_method='alipay' if status != 'pending' else None,
                        remark='',
                        created_at=order_date,
                    )
                    db.session.add(order)
                    db.session.flush()
                    
                    # 创建订单项
                    for item_data in order_items_data:
                        order_item = OrderItem(
                            order_id=order.id,
                            product_id=item_data['product'].id,
                            quantity=item_data['quantity'],
                            price=item_data['price'],
                            subtotal=item_data['subtotal'],
                        )
                        db.session.add(order_item)
    
    db.session.commit()
    
    # 统计数据
    product_count = Product.query.count()
    shop_count = Shop.query.count()
    order_count = Order.query.count()
    print(f"[SUCCESS] 已创建 {product_count} 个商品，{shop_count} 个店铺，{len(categories)} 个分类，{order_count} 个历史订单")