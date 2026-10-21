"""
快速初始化测试数据
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app import create_app
from models import db, User, UserRole, Shop, Category, Product


def init():
    app = create_app()

    with app.app_context():
        print("🔧 开始初始化数据...")

        # 检查是否有用户
        user_count = User.query.count()
        print(f"当前用户数量: {user_count}")

        if user_count == 0:
            print("📝 创建测试数据...")

            # 创建管理员
            admin = User(
                username='admin',
                email='admin@retail.com',
                role=UserRole.ADMIN,
                phone='13800000000'
            )
            admin.set_password('admin123')
            db.session.add(admin)

            # 创建卖家
            seller = User(
                username='seller1',
                email='seller1@test.com',
                role=UserRole.SELLER,
                phone='13800000001'
            )
            seller.set_password('123456')
            db.session.add(seller)
            db.session.flush()

            # 创建店铺
            shop = Shop(
                owner_id=seller.id,
                shop_name='数码专营店',
                description='专业销售电子产品',
                is_verified=True
            )
            db.session.add(shop)
            db.session.flush()

            # 创建分类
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

            # 创建商品 - 电子产品
            products = [
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='iPhone 15 Pro',
                    description='苹果最新旗舰手机，搭载A17 Pro芯片',
                    price=7999,
                    original_price=8999,
                    stock=100,
                    sales=250,
                    rating=4.8,
                    review_count=128,
                    tags='手机,苹果,5G'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='MacBook Pro 14',
                    description='苹果笔记本电脑，M3 Pro芯片',
                    price=14999,
                    original_price=16999,
                    stock=50,
                    sales=89,
                    rating=4.9,
                    review_count=56,
                    tags='电脑,苹果,办公'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='iPad Pro 12.9',
                    description='苹果平板，M2芯片',
                    price=8499,
                    original_price=9299,
                    stock=80,
                    sales=156,
                    rating=4.7,
                    review_count=89,
                    tags='平板,苹果,创作'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='Samsung Galaxy S24',
                    description='三星旗舰手机，骁龙8 Gen 3',
                    price=6999,
                    original_price=7699,
                    stock=120,
                    sales=198,
                    rating=4.6,
                    review_count=234,
                    tags='手机,三星,安卓'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='华为 Mate 60 Pro',
                    description='华为旗舰手机，麒麟芯片',
                    price=6499,
                    original_price=6999,
                    stock=200,
                    sales=312,
                    rating=4.9,
                    review_count=456,
                    tags='手机,华为,国产'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='小米14 Pro',
                    description='小米旗舰手机，骁龙8 Gen 3',
                    price=4999,
                    original_price=5499,
                    stock=300,
                    sales=456,
                    rating=4.5,
                    review_count=678,
                    tags='手机,小米,性价比'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='OPPO Find X7',
                    description='OPPO旗舰手机，天玑9300',
                    price=5999,
                    original_price=6499,
                    stock=180,
                    sales=267,
                    rating=4.6,
                    review_count=345,
                    tags='手机,OPPO,影像'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[0].id,
                    name='vivo X100 Pro',
                    description='vivo旗舰手机，蔡司影像',
                    price=5499,
                    original_price=5999,
                    stock=150,
                    sales=189,
                    rating=4.7,
                    review_count=223,
                    tags='手机,vivo,蔡司'
                ),
                # 手机配件
                Product(
                    shop_id=shop.id,
                    category_id=categories[1].id,
                    name='AirPods Pro 2',
                    description='苹果无线蓝牙耳机',
                    price=1899,
                    original_price=2199,
                    stock=200,
                    sales=500,
                    rating=4.7,
                    review_count=234,
                    tags='耳机,苹果,无线'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[1].id,
                    name='MagSafe充电器',
                    description='苹果磁吸无线充电器',
                    price=329,
                    original_price=399,
                    stock=500,
                    sales=890,
                    rating=4.5,
                    review_count=567,
                    tags='充电器,苹果,无线'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[1].id,
                    name='手机壳 iPhone 15',
                    description='高品质硅胶手机壳',
                    price=59,
                    original_price=89,
                    stock=1000,
                    sales=1567,
                    rating=4.4,
                    review_count=890,
                    tags='手机壳,保护套,硅胶'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[1].id,
                    name='钢化膜 iPhone 15',
                    description='高清钢化玻璃膜',
                    price=29,
                    original_price=49,
                    stock=2000,
                    sales=3456,
                    rating=4.3,
                    review_count=1567,
                    tags='钢化膜,保护膜,玻璃'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[1].id,
                    name='无线充电板',
                    description='15W快速无线充电',
                    price=129,
                    original_price=169,
                    stock=300,
                    sales=789,
                    rating=4.5,
                    review_count=456,
                    tags='无线充电,快充,通用'
                ),
                # 电脑办公
                Product(
                    shop_id=shop.id,
                    category_id=categories[2].id,
                    name='ThinkPad X1 Carbon',
                    description='联想商务笔记本',
                    price=12999,
                    original_price=14999,
                    stock=40,
                    sales=56,
                    rating=4.8,
                    review_count=34,
                    tags='电脑,联想,商务'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[2].id,
                    name='Dell XPS 13',
                    description='戴尔高端笔记本',
                    price=9999,
                    original_price=11999,
                    stock=70,
                    sales=123,
                    rating=4.7,
                    review_count=78,
                    tags='电脑,戴尔,轻薄'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[2].id,
                    name='Logitech MX Master 3',
                    description='罗技无线鼠标',
                    price=599,
                    original_price=699,
                    stock=300,
                    sales=654,
                    rating=4.9,
                    review_count=345,
                    tags='鼠标,罗技,办公'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[2].id,
                    name='机械键盘 RGB',
                    description='青轴机械键盘',
                    price=399,
                    original_price=499,
                    stock=200,
                    sales=432,
                    rating=4.6,
                    review_count=234,
                    tags='键盘,机械,RGB'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[2].id,
                    name='AOC显示器 27寸',
                    description='2K高清显示器',
                    price=1299,
                    original_price=1599,
                    stock=150,
                    sales=345,
                    rating=4.5,
                    review_count=167,
                    tags='显示器,AOC,2K'
                ),
                # 家用电器
                Product(
                    shop_id=shop.id,
                    category_id=categories[3].id,
                    name='小米电视65寸',
                    description='小米智能电视',
                    price=3499,
                    original_price=3999,
                    stock=150,
                    sales=234,
                    rating=4.6,
                    review_count=156,
                    tags='电视,小米,智能'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[3].id,
                    name='格力空调',
                    description='格力变频空调',
                    price=4999,
                    original_price=5499,
                    stock=80,
                    sales=112,
                    rating=4.7,
                    review_count=67,
                    tags='空调,格力,家电'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[3].id,
                    name='美的冰箱',
                    description='双开门智能冰箱',
                    price=5999,
                    original_price=6999,
                    stock=60,
                    sales=89,
                    rating=4.6,
                    review_count=45,
                    tags='冰箱,美的,智能'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[3].id,
                    name='海尔洗衣机',
                    description='滚筒洗衣机',
                    price=3999,
                    original_price=4499,
                    stock=100,
                    sales=167,
                    rating=4.5,
                    review_count=89,
                    tags='洗衣机,海尔,滚筒'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[3].id,
                    name='九阳豆浆机',
                    description='全自动豆浆机',
                    price=299,
                    original_price=399,
                    stock=400,
                    sales=789,
                    rating=4.4,
                    review_count=345,
                    tags='豆浆机,九阳,厨房'
                ),
                # 数码配件
                Product(
                    shop_id=shop.id,
                    category_id=categories[4].id,
                    name='Anker充电宝',
                    description='大容量移动电源',
                    price=299,
                    original_price=349,
                    stock=400,
                    sales=1234,
                    rating=4.8,
                    review_count=789,
                    tags='充电宝,Anker,便携'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[4].id,
                    name='Ugreen数据线',
                    description='高品质快充数据线',
                    price=49,
                    original_price=69,
                    stock=1000,
                    sales=2345,
                    rating=4.6,
                    review_count=1234,
                    tags='数据线,Ugreen,快充'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[4].id,
                    name='SanDisk U盘 128GB',
                    description='高速USB3.0 U盘',
                    price=129,
                    original_price=159,
                    stock=500,
                    sales=876,
                    rating=4.7,
                    review_count=456,
                    tags='U盘,SanDisk,存储'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[4].id,
                    name='USB-C转接头',
                    description='多功能转接器',
                    price=79,
                    original_price=99,
                    stock=300,
                    sales=567,
                    rating=4.5,
                    review_count=289,
                    tags='转接头,USB-C,多功能'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[4].id,
                    name='读卡器',
                    description='多合一读卡器',
                    price=69,
                    original_price=89,
                    stock=250,
                    sales=445,
                    rating=4.4,
                    review_count=198,
                    tags='读卡器,多合一,SD卡'
                ),
                # 智能穿戴
                Product(
                    shop_id=shop.id,
                    category_id=categories[5].id,
                    name='Apple Watch Ultra 2',
                    description='苹果运动手表',
                    price=6499,
                    original_price=6999,
                    stock=60,
                    sales=78,
                    rating=4.8,
                    review_count=45,
                    tags='手表,苹果,运动'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[5].id,
                    name='华为手表 GT4',
                    description='华为智能手表',
                    price=1499,
                    original_price=1699,
                    stock=200,
                    sales=345,
                    rating=4.6,
                    review_count=178,
                    tags='手表,华为,智能'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[5].id,
                    name='小米手环8',
                    description='小米智能手环',
                    price=299,
                    original_price=349,
                    stock=500,
                    sales=890,
                    rating=4.5,
                    review_count=456,
                    tags='手环,小米,运动'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[5].id,
                    name='Amazfit GTS 4',
                    description='华米智能手表',
                    price=999,
                    original_price=1199,
                    stock=150,
                    sales=234,
                    rating=4.4,
                    review_count=123,
                    tags='手表,华米,健康'
                ),
                # 影音娱乐
                Product(
                    shop_id=shop.id,
                    category_id=categories[6].id,
                    name='Sony WH-1000XM5',
                    description='索尼降噪耳机',
                    price=2499,
                    original_price=2999,
                    stock=100,
                    sales=267,
                    rating=4.9,
                    review_count=156,
                    tags='耳机,Sony,降噪'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[6].id,
                    name='Bose QuietComfort',
                    description='Bose降噪耳机',
                    price=2299,
                    original_price=2699,
                    stock=80,
                    sales=189,
                    rating=4.8,
                    review_count=98,
                    tags='耳机,Bose,降噪'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[6].id,
                    name='JBL Flip 6',
                    description='JBL蓝牙音箱',
                    price=899,
                    original_price=1099,
                    stock=200,
                    sales=456,
                    rating=4.6,
                    review_count=234,
                    tags='音箱,JBL,蓝牙'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[6].id,
                    name='投影仪',
                    description='家用高清投影仪',
                    price=2999,
                    original_price=3499,
                    stock=80,
                    sales=134,
                    rating=4.5,
                    review_count=78,
                    tags='投影仪,家用,高清'
                ),
                # 游戏设备
                Product(
                    shop_id=shop.id,
                    category_id=categories[7].id,
                    name='PlayStation 5',
                    description='索尼游戏机',
                    price=3899,
                    original_price=4299,
                    stock=100,
                    sales=345,
                    rating=4.9,
                    review_count=189,
                    tags='游戏机,PS5,索尼'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[7].id,
                    name='Xbox Series X',
                    description='微软游戏机',
                    price=3499,
                    original_price=3999,
                    stock=120,
                    sales=278,
                    rating=4.8,
                    review_count=145,
                    tags='游戏机,Xbox,微软'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[7].id,
                    name='Switch OLED',
                    description='任天堂游戏机',
                    price=2599,
                    original_price=2999,
                    stock=150,
                    sales=456,
                    rating=4.7,
                    review_count=234,
                    tags='游戏机,Switch,任天堂'
                ),
                Product(
                    shop_id=shop.id,
                    category_id=categories[7].id,
                    name='游戏手柄',
                    description='无线游戏手柄',
                    price=299,
                    original_price=399,
                    stock=300,
                    sales=567,
                    rating=4.6,
                    review_count=289,
                    tags='手柄,游戏,无线'
                ),
            ]
            db.session.add_all(products)

            # 创建买家
            buyer = User(
                username='buyer1',
                email='buyer1@test.com',
                role=UserRole.BUYER,
                phone='13900000001'
            )
            buyer.set_password('123456')
            db.session.add(buyer)

            db.session.commit()
            print("✅ 测试数据创建成功！")
            print("\n🔑 测试账号：")
            print("  管理员: admin / admin123")
            print("  卖家: seller1 / 123456")
            print("  买家: buyer1 / 123456")
            print(f"\n📦 已创建 {len(products)} 个商品，{len(categories)} 个分类")
        else:
            print("✅ 数据已存在，跳过初始化")

            # 显示所有用户
            users = User.query.all()
            print("\n📊 现有用户：")
            for user in users:
                print(f"  - {user.username} ({user.role.value})")

            # 显示商品数量
            product_count = Product.query.count()
            print(f"\n📦 现有商品数量: {product_count}")


if __name__ == '__main__':
    try:
        init()
    except Exception as e:
        print(f"❌ 初始化失败: {e}")
        import traceback

        traceback.print_exc()
