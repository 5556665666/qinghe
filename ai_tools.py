"""AI 导购可调用的工具集

把商品检索、评价读取、分类查询封装成 OpenAI function-calling 工具，
让大模型在回答前先主动查真实数据，而不是只依赖提示词里塞进去的静态文本。

工具数量刻意保持精简（3 个），够用即可——工具过多会让模型在选择上犹豫，
反而不如「少而清晰」的工具集准确。
"""
from sqlalchemy import or_

from models import Category, Product, Review, effective_price

SORT_FIELDS = {"sales", "price", "rating", "review_count", "created_at"}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_categories",
            "description": (
                "列出本店全部商品分类及其分类 id。当买家用口语提到品类（如「水果」「叶菜」「干货」）时，"
                "先调用本工具确认本店确实有该分类，再决定用分类还是关键词检索。"
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": (
                "按关键词、分类、价格区间、最低评分检索本店在售商品，"
                "返回匹配商品的价格、原价、评分、评价数、销量、库存、分类与店铺。"
                "只要买家的需求涉及具体商品、预算或品质要求，就必须调用本工具拿真实结果，"
                "绝对不要凭空编造商品。如果第一次没查到合适的，可以调整条件（换关键词、换分类、放宽价格）再查。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "搜索关键词，命中商品名称、描述或标签"},
                    "category_id": {"type": "integer", "description": "分类 id，可先用 list_categories 获取"},
                    "min_price": {"type": "number", "description": "最低价格（元）"},
                    "max_price": {"type": "number", "description": "最高价格（元），如买家说「500元以内」就填 500"},
                    "min_rating": {"type": "number", "description": "最低评分，满分 5，例如「口碑好」可取 4.3"},
                    "sort_by": {
                        "type": "string",
                        "enum": ["sales", "price", "rating", "review_count", "created_at"],
                        "description": "排序字段，默认 sales",
                    },
                    "order": {"type": "string", "enum": ["asc", "desc"], "description": "默认 desc"},
                    "limit": {"type": "integer", "description": "返回条数，默认 8，最多 20"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_reviews",
            "description": (
                "读取某个商品的真实买家评价原文与星级。"
                "当买家关心口碑、质量、耐用度，或问「差评都在说什么」这类问题时调用，"
                "总结时必须基于读到的评价原文，不要自己发挥。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "商品 id，来自 search_products 的返回结果"},
                    "limit": {"type": "integer", "description": "读取条数，默认 6，最多 15"},
                },
                "required": ["product_id"],
            },
        },
    },
]


def _clamp(value, low, high, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _product_brief(product):
    """工具返回给模型的商品字段。

    刻意不含图片与长描述：这些内容对模型判断无用，反而会显著增加 token 消耗。
    """
    return {
        "id": product.id,
        "name": product.name,
        "category_id": product.category_id,
        "category_name": product.category.name if product.category else "",
        "price": effective_price(product),
        "list_price": product.price,
        "original_price": product.original_price,
        "rating": product.rating,
        "review_count": product.review_count,
        "sales": product.sales,
        "stock": product.stock,
        "tags": product.tags.split(",") if product.tags else [],
        "shop_name": product.shop.shop_name if product.shop else "",
    }


def _list_categories():
    categories = Category.query.order_by(Category.id).all()
    return {
        "count": len(categories),
        "categories": [{"id": item.id, "name": item.name} for item in categories],
    }


def _num(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _search_products(args):
    """按模型给出的条件检索商品。

    这里不做任何「自动放宽」——条件由模型自己决定，查不到它会自己调整再查，
    这比后端猜它的意图更可靠，也避免了「回答里说没有、列表却塞满商品」的自相矛盾。
    """
    query = Product.query.filter_by(status="active")

    keyword = args.get("keyword")
    if isinstance(keyword, str) and keyword.strip():
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                Product.name.like(like),
                Product.description.like(like),
                Product.tags.like(like),
            )
        )

    category_id = args.get("category_id")
    if isinstance(category_id, (int, float)) and not isinstance(category_id, bool):
        query = query.filter_by(category_id=int(category_id))

    min_price = _num(args.get("min_price"))
    if min_price is not None:
        query = query.filter(Product.price >= min_price)

    max_price = _num(args.get("max_price"))
    if max_price is not None:
        query = query.filter(Product.price <= max_price)

    min_rating = _num(args.get("min_rating"))
    if min_rating is not None:
        query = query.filter(Product.rating >= min_rating)

    sort_by = args.get("sort_by") if args.get("sort_by") in SORT_FIELDS else "sales"
    field = getattr(Product, sort_by)
    query = query.order_by(field.asc() if args.get("order") == "asc" else field.desc())

    limit = _clamp(args.get("limit"), 1, 20, 8)
    products = query.limit(limit).all()

    return {
        "count": len(products),
        "products": [_product_brief(product) for product in products],
    }


def _get_product_reviews(args):
    product_id = args.get("product_id")
    if not isinstance(product_id, (int, float)) or isinstance(product_id, bool):
        return {"error": "product_id 必须是数字"}

    product = Product.query.get(int(product_id))
    if not product:
        return {"error": f"商品 {int(product_id)} 不存在"}

    limit = _clamp(args.get("limit"), 1, 15, 6)
    reviews = (
        Review.query.filter_by(product_id=product.id)
        .order_by(Review.created_at.desc())
        .limit(limit)
        .all()
    )

    return {
        "product_id": product.id,
        "product_name": product.name,
        "rating": product.rating,
        "review_count": product.review_count,
        "fetched": len(reviews),
        "reviews": [
            {"rating": item.rating, "content": (item.content or "").strip()[:200]}
            for item in reviews
        ],
    }


def execute(name, args):
    """执行一次工具调用。任何异常都转成 error 字段返回，保证 Agent 循环不中断。"""
    args = args if isinstance(args, dict) else {}
    try:
        if name == "list_categories":
            return _list_categories()
        if name == "search_products":
            return _search_products(args)
        if name == "get_product_reviews":
            return _get_product_reviews(args)
        return {"error": f"未知工具：{name}"}
    except Exception as exc:  # 工具出错不应该让整轮对话失败
        return {"error": str(exc)[:200]}
