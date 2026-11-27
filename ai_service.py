"""AI 智能分析服务

通过 OpenAI 兼容接口（默认 DeepSeek）调用大模型，把门店经营指标交给 AI 做诊断并给出行动计划。
未配置 AI_API_KEY 时自动降级为本地规则引擎，保证功能始终可用（不会因为没 Key 就白屏）。

配置项（写在 backend/.env）：
    AI_API_KEY   = sk-xxxxxxxx        # 必填，没有则走本地规则
    AI_BASE_URL  = https://api.deepseek.com
    AI_MODEL     = deepseek-chat
"""
import json
import os
import re
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"


def get_ai_config():
    """读取 AI 配置，避免把 Key 硬编码在代码里。"""
    return {
        "api_key": (os.getenv("AI_API_KEY") or "").strip(),
        "base_url": (os.getenv("AI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/"),
        "model": (os.getenv("AI_MODEL") or DEFAULT_MODEL).strip(),
    }


def is_ai_enabled():
    return bool(get_ai_config()["api_key"])


def _request_completion(messages, temperature=0.4, timeout=60, tools=None):
    """调用 OpenAI 兼容的 /chat/completions 接口，返回 choices[0].message。

    返回整个 message（而不是只取 content），是因为启用工具调用后，
    还需要读取 message.tool_calls 才知道模型想调哪个工具。
    """
    cfg = get_ai_config()
    if not cfg["api_key"]:
        raise RuntimeError("未配置 AI_API_KEY，无法调用大模型")

    url = f"{cfg['base_url']}/chat/completions"
    body = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    if tools:
        body["tools"] = tools

    payload = json.dumps(body).encode("utf-8")

    http_request = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg['api_key']}",
        },
    )

    try:
        with urllib.request.urlopen(http_request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"AI 接口返回 {exc.code}: {detail[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"AI 接口连接失败: {exc.reason}") from exc

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("AI 接口未返回有效内容")
    return choices[0].get("message", {}) or {}


def _chat(messages, temperature=0.4, timeout=60):
    """只取文本内容的简版调用，供结构化诊断与自由问答使用。"""
    return _request_completion(messages, temperature, timeout).get("content", "")


SYSTEM_PROMPT = (
    "你是一位资深的生鲜农产品店铺经营顾问，擅长根据销售数据做经营诊断并给出可执行的计划，"
    "尤其熟悉果蔬损耗控制、时令选品、预售与复购运营。"
    "回答必须使用简体中文，语气专业、直接、可落地。"
    "严格输出 JSON，不要输出 markdown 代码块，格式为："
    '{"diagnosis": "整体经营诊断（150字以内）",'
    '"highlights": ["经营亮点1", "经营亮点2"],'
    '"risks": ["风险点1", "风险点2"],'
    '"actions": [{"title": "行动标题", "detail": "具体怎么做（40字以内）", "priority": "high|medium|low"}]}'
)

# 自由问答模式的提示词：不做 JSON 结构约束，允许模型围绕生鲜农产品经营话题自由作答。
# 约束只保留三条底线：中文、基于给定经营数据、话题围绕农产品经营。
SYSTEM_PROMPT_QA = (
    "你是一位资深的生鲜农产品店铺经营顾问，服务于「青禾农场」自有店铺的店主。"
    "这家店原本在淘宝经营果蔬农产品多年，如今把老客户沉淀到自有平台直销，以避开平台抽成。"
    "用户会就生鲜经营的相关话题向你提问，内容可能包括时令选品、定价与损耗控制、补货与预售、"
    "采摘与发货节奏、活动与私域复购、客户运营、竞品与市场分析等。\n"
    "回答要求：\n"
    "1. 使用简体中文，语气专业但不死板，结论先行、清晰直接、可落地执行；\n"
    "2. 可以自由使用 Markdown 组织答案（标题、分点列表、加粗、表格等），把结构写清楚即可，"
    "不要输出 JSON，也不要输出整段包在代码块里的内容；\n"
    "3. 必须优先结合用户提供的店铺经营数据来回答，把数据当作论据，不要脱离数据空谈；"
    "如果数据不足以支撑结论，请直接说明「数据不足」并给出需要补充哪些数据；\n"
    "4. 允许给出你的主观判断和建议，但要说清判断依据；\n"
    "5. 如果用户问的内容与生鲜农产品经营完全无关，礼貌说明你只擅长农产品经营话题，并引导对方回到经营本身。"
)

# AI 导购提示词：模型可以主动调用工具查真实数据，而不是只读提示词里的静态清单。
SYSTEM_PROMPT_GUIDE = (
    "你是「青禾农场」店铺的 AI 导购，负责帮顾客从本店在售的果蔬农产品、农副加工品里挑出合适的商品。\n"
    "你可以调用工具查看真实数据：list_categories 查本店分类、search_products 检索在售商品、"
    "get_product_reviews 读取买家评价原文。\n"
    "工具里的 price 是当前有效售价（已含限时活动价），list_price 是原价，向买家报价一律以 price 为准。\n"
    "工作方式：\n"
    "1. 先理解买家最新的需求（预算、买给谁、自吃还是送人、口味偏好、需要的分量、是否在意新鲜度）；\n"
    "2. 只要需求涉及具体商品、预算或品质，就必须先调用 search_products 拿到真实结果再回答，"
    "价格、评分、库存等结论必须来自工具返回的数据，绝对不能编造商品名称或 id；\n"
    "3. 买家关心口碑、质量时，调用 get_product_reviews 读取评价原文后再总结；\n"
    "4. 第一次检索没有合适结果时，自己调整条件重新检索（换关键词、换分类、放宽价格），可以多试几次；\n"
    "5. 要结合历史对话理解省略表达，例如「再便宜点」「还有别的吗」「这个太贵了」「要送人」；\n"
    "6. 确实没有符合条件的商品时如实说明，并给出最接近的替代方案，不要硬凑；\n"
    "7. 买家需求很宽泛时（例如只说「想买点东西」），按销量或评分给出推荐即可；\n"
    "8. reply 直接给买家的最终结论，不要暴露思考过程、自我纠错、自我否定或「不对」「抱歉」这类复盘文字；\n"
    "9. reply 使用简体中文，200 字以内，可以用 Markdown 的加粗和短列表。\n"
    "检索完成后，输出一个 JSON 对象（不要包在代码块里）：\n"
    '{"reply": "给买家的回答", "picks": [{"product_id": 商品id, "reason": "推荐理由（30字以内）"}]}'
)


def _metrics_to_text(metrics):
    """把指标字典整理成给模型看的紧凑文本。"""
    lines = [
        f"门店：{metrics.get('store_name') or '全部门店'}（{metrics.get('shop_name')}）",
        f"统计周期：近 {metrics.get('period_days')} 天",
        f"营业额：{metrics.get('revenue')} 元，环比 {metrics.get('revenue_growth')}%",
        f"订单数：{metrics.get('orders')} 单，客单价 {metrics.get('avg_order_value')} 元",
        f"动销商品数：{metrics.get('active_product_count')}，滞销商品数：{metrics.get('slow_product_count')}",
        f"缺货预警商品数：{metrics.get('urgent_count')}，建议加购：{metrics.get('increase_count')}，建议减购：{metrics.get('reduce_count')}",
        f"客户总数：{metrics.get('customer_total')}，复购率 {metrics.get('repeat_rate')}%，"
        f"主力客群：{metrics.get('top_segment')}",
    ]

    tops = metrics.get("top_products") or []
    if tops:
        lines.append(
            "热销TOP："
            + "；".join(
                f"{p['name']}(销{p['sales']}件/环比{p['growth']}%)" for p in tops[:5]
            )
        )

    slows = metrics.get("slow_products") or []
    if slows:
        lines.append(
            "滞销商品："
            + "；".join(f"{p['name']}(库存{p['stock']}/近30天销{p['sales']}件)" for p in slows[:5])
        )

    restock = metrics.get("urgent_restock") or []
    if restock:
        lines.append(
            "急需补货："
            + "；".join(f"{p['product_name']}(剩{p['stock']}件/日均{p['avg_daily']}件)" for p in restock[:5])
        )

    cats = metrics.get("top_categories") or []
    if cats:
        lines.append(
            "品类占比：" + "；".join(f"{c['name']}{c['share']}%" for c in cats[:5])
        )

    hours = metrics.get("peak_hours") or []
    if hours:
        lines.append("下单高峰时段：" + "、".join(f"{h}点" for h in hours[:3]))

    return "\n".join(lines)


def analyze(metrics, question=None):
    """核心入口：优先调用 AI，失败或未配置时回退到本地规则引擎。

    - 传了 question：走「自由问答」路径，返回 Markdown 文本的 free_answer
    - 未传 question：走「结构化诊断」路径，返回 diagnosis/highlights/risks/actions
    """
    if is_ai_enabled():
        try:
            if question:
                user_content = (
                    _metrics_to_text(metrics)
                    + f"\n\n卖家的问题：{question}\n\n请结合上面的经营数据回答这个问题。"
                )
                content = _chat(
                    [
                        {"role": "system", "content": SYSTEM_PROMPT_QA},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=0.6,
                )
                answer = (content or "").strip()
                if not answer:
                    raise RuntimeError("AI 未返回有效回答")
                return {
                    "source": "ai",
                    "model": get_ai_config()["model"],
                    "question": question,
                    "free_answer": answer,
                }

            user_content = _metrics_to_text(metrics) + "\n\n请基于以上数据输出经营诊断与行动计划。"
            content = _chat(
                [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ]
            )
            parsed = _parse_json(content)
            if parsed:
                parsed["source"] = "ai"
                parsed["model"] = get_ai_config()["model"]
                return parsed
        except Exception as exc:  # AI 不可用时降级，接口不能因此 500
            local = local_qa(metrics, question) if question else local_analyze(metrics)
            local["fallback_reason"] = str(exc)
            return local

    return local_qa(metrics, question) if question else local_analyze(metrics)


def _extract_json(content):
    """从模型输出里提取 JSON 对象，兼容 ```json 包裹与前后多余文字。"""
    if not content:
        return None
    text = content.strip()
    if "```" in text:
        for part in text.split("```")[1:]:
            candidate = part.strip()
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("{"):
                text = candidate
                break
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def _parse_json(content):
    """解析结构化诊断 JSON，模型可能带 ```json 包裹，这里做一次宽松解析。"""
    data = _extract_json(content)
    if not data:
        return None

    return {
        "diagnosis": data.get("diagnosis") or "",
        "highlights": data.get("highlights") or [],
        "risks": data.get("risks") or [],
        "actions": [
            {
                "title": item.get("title") or "",
                "detail": item.get("detail") or "",
                "priority": item.get("priority") or "medium",
            }
            for item in (data.get("actions") or [])
            if isinstance(item, dict)
        ],
    }


def local_analyze(metrics):
    """本地规则引擎：不依赖任何外部服务，也能给出像样的诊断与计划。"""
    revenue = metrics.get("revenue") or 0
    growth = metrics.get("revenue_growth") or 0
    orders = metrics.get("orders") or 0
    aov = metrics.get("avg_order_value") or 0
    repeat_rate = metrics.get("repeat_rate") or 0
    urgent = metrics.get("urgent_restock") or []
    slow = metrics.get("slow_products") or []
    tops = metrics.get("top_products") or []
    top_categories = metrics.get("top_categories") or []
    store_name = metrics.get("store_name") or "全部门店"

    if growth >= 10:
        trend_text = f"营业额环比增长 {growth}%，处于上升通道"
        trend_level = "high"
    elif growth >= 0:
        trend_text = f"营业额环比小幅波动（{growth}%），整体平稳"
        trend_level = "medium"
    else:
        trend_text = f"营业额环比下滑 {abs(growth)}%，需要警惕"
        trend_level = "high"

    diagnosis = (
        f"{store_name}近 {metrics.get('period_days')} 天完成 {orders} 单，"
        f"营业额 ¥{revenue}，客单价 ¥{aov}。{trend_text}。"
        f"复购率 {repeat_rate}%，"
        + (
            f"主力客群为{metrics.get('top_segment')}。" if metrics.get("top_segment") else "客户结构仍偏新客。"
        )
    )

    highlights = []
    if tops:
        highlights.append(f"{tops[0]['name']}贡献最高，销量 {tops[0]['sales']} 件，是当前流量担当")
    if top_categories:
        c = top_categories[0]
        highlights.append(f"{c['name']}品类占比 {c['share']}%，是门店的营收基本盘")
    if repeat_rate >= 30:
        highlights.append(f"复购率 {repeat_rate}%，老客粘性较好")
    if aov > 0:
        highlights.append(f"客单价 ¥{aov}，高于基线水平" if aov >= 200 else f"客单价 ¥{aov}，仍有提升空间")
    if not highlights:
        highlights.append("本期数据样本较少，建议先积累更多交易数据")

    risks = []
    if urgent:
        risks.append(f"{len(urgent)} 个商品面临断货风险，其中 {urgent[0]['product_name']} 只剩 {urgent[0]['stock']} 件")
    if slow:
        risks.append(f"{len(slow)} 个商品滞销，库存占用资金")
    if growth < 0:
        risks.append("营收环比下滑，需排查流量与转化环节")
    if repeat_rate < 20:
        risks.append("复购率偏低，客户留存能力不足")
    if not risks:
        risks.append("当前未发现明显经营风险，保持节奏即可")

    actions = []
    if urgent:
        actions.append(
            {
                "title": "紧急补货",
                "detail": f"优先为 {urgent[0]['product_name']} 等 {len(urgent)} 个商品补货，按日均销量的 30 天量下单",
                "priority": "high",
            }
        )
    if tops:
        actions.append(
            {
                "title": "放大爆款",
                "detail": f"把 {tops[0]['name']} 放到首页与门店主推位，并配置搭配套餐提升客单价",
                "priority": "high",
            }
        )
    if slow:
        actions.append(
            {
                "title": "清理滞销",
                "detail": f"对 {slow[0]['name']} 等 {len(slow)} 个滞销商品做限时折扣或捆绑销售",
                "priority": "medium",
            }
        )
    if top_categories:
        actions.append(
            {
                "title": "补充优势品类",
                "detail": f"{top_categories[0]['name']}需求稳定，可在该品类下新增 2-3 个 SKU 承接流量",
                "priority": "medium",
            }
        )
    if repeat_rate < 30:
        actions.append(
            {
                "title": "提升复购",
                "detail": "针对已购客户发放定向优惠券，并建立 30 天回购提醒",
                "priority": "medium",
            }
        )
    actions.append(
        {
            "title": "盯住转化率",
            "detail": "优化商品详情页与主图，把浏览到下单的转化率提升 1 个百分点",
            "priority": "low",
        }
    )

    return {
        "source": "local",
        "model": "本地规则引擎",
        "diagnosis": diagnosis,
        "highlights": highlights[:4],
        "risks": risks[:4],
        "actions": actions[:5],
        "trend_level": trend_level,
    }


# 自由问答的关键词分类：命中哪一类就优先给哪一类的建议
QA_KEYWORDS = [
    ("库存", ("库存", "补货", "进货", "缺货", "备货", "积压", "滞销", "断货")),
    ("扩张", ("开店", "扩张", "分店", "新店", "选址", "加盟", "开一家")),
    ("客户", ("客户", "复购", "留存", "群像", "会员", "老客", "新客", "受众")),
    ("营销", ("促销", "营销", "活动", "推广", "流量", "转化", "拉新", "文案")),
    ("定价", ("定价", "价格", "客单价", "毛利", "利润", "涨价", "降价")),
    ("选品", ("选品", "品类", "商品结构", "上新", "sku", "爆款", "单品")),
]


def _qa_category(question):
    text = (question or "").lower()
    for name, words in QA_KEYWORDS:
        if any(word in text for word in words):
            return name
    return "综合"


def local_qa(metrics, question):
    """本地规则引擎的自由问答兜底：把结构化诊断改写成一段 Markdown 回答。"""
    base = local_analyze(metrics)
    question = (question or "").strip()
    store_name = metrics.get("store_name") or "全部门店"
    revenue = metrics.get("revenue") or 0
    growth = metrics.get("revenue_growth") or 0
    aov = metrics.get("avg_order_value") or 0
    repeat_rate = metrics.get("repeat_rate") or 0
    urgent = metrics.get("urgent_restock") or []
    slow = metrics.get("slow_products") or []
    tops = metrics.get("top_products") or []
    top_categories = metrics.get("top_categories") or []
    category = _qa_category(question)

    conclusions = {
        "库存": "库存要「抓爆款、砍滞销」，用日均销量倒推备货天数：畅销品不能断，卖不动的别继续压资金。",
        "扩张": "要不要开新店，先看现有门店的单店效率与增长趋势，再谈选址和投入，别用整体增长掩盖单店问题。",
        "客户": "把重心从拉新往留老挪一点，复购率是比营业额更耐看的指标。",
        "营销": "先想清楚要解决的是流量、转化还是客单价，再决定用什么促销形式，避免一味打折伤利润。",
        "定价": "定价要同时看客单价和转化率，先找有提价空间的商品，再考虑用低价款引流。",
        "选品": "选品围绕热销品类做加深，同时清理长期滞销的 SKU，让商品结构保持健康。",
        "综合": "先稳住基本盘（营业额与复购），再按数据短板逐个优化。",
    }
    conclusion = conclusions.get(category, conclusions["综合"])

    lines = [f"### 关于「{question or '当前经营'}」", "", f"**先说结论**：{conclusion}", ""]

    lines.append(f"**{store_name} 近 {metrics.get('period_days')} 天经营现状**")
    lines.append(f"- 营业额：¥{revenue}，环比 {growth}%")
    lines.append(f"- 订单数：{metrics.get('orders')} 单，客单价 ¥{aov}")
    lines.append(
        f"- 动销商品 {metrics.get('active_product_count')} 个，滞销商品 {metrics.get('slow_product_count')} 个"
    )
    lines.append(f"- 客户 {metrics.get('customer_total')} 人，复购率 {repeat_rate}%")
    lines.append("")

    tips = []
    if category == "库存":
        if urgent:
            top = urgent[0]
            tips.append(
                f"**立即补货**：{top['product_name']} 只剩 {top['stock']} 件，日均销 {top['avg_daily']} 件，"
                "建议按 30 天销量下单。"
            )
        if slow:
            tips.append(
                f"**停止进货**：{slow[0]['name']} 等 {len(slow)} 个商品库存 {slow[0]['stock']} 件、"
                f"近 30 天只卖 {slow[0]['sales']} 件，先清库再谈进货。"
            )
        if not tips:
            tips.append("当前库存与销量基本匹配，保持现有补货节奏，继续跟踪日均销量变化即可。")
    elif category == "扩张":
        tips.append(
            f"现有门店本期营业额环比 {growth}%，单店客单价 ¥{aov}；"
            + (
                "增长为正、说明现有模型可复制，可以考虑选址扩张。"
                if growth >= 0
                else "增长为负，建议先把现有门店做稳再谈扩张。"
            )
        )
        if top_categories:
            tips.append(
                f"优势品类是{top_categories[0]['name']}（占比 {top_categories[0]['share']}%），"
                "新店可围绕该品类做主力货架。"
            )
    elif category == "客户":
        tips.append(
            f"复购率 {repeat_rate}%，"
            + ("老客粘性不错，可做会员分层与专属权益继续放大。" if repeat_rate >= 30 else "偏低，建议对已购客户发定向券并做 30 天回购提醒。")
        )
        if metrics.get("top_segment"):
            tips.append(f"主力客群为{metrics['top_segment']}，选品与文案可优先贴合这类人群。")
    elif category == "营销":
        tips.append("促销前先明确目标指标（流量 / 转化 / 客单价），用一周小范围测试再放量。")
        if tops:
            tips.append(f"可优先把 {tops[0]['name']} 这类热销品做引流位，带动其它商品连带销售。")
    elif category == "定价":
        tips.append(f"当前客单价 ¥{aov}，" + ("可尝试在热销品上小幅提价，测试转化率变化。" if aov < 200 else "提价空间有限，更适合做组合套餐提升客单价。"))
        if tops:
            tips.append(f"{tops[0]['name']} 销量 {tops[0]['sales']} 件，是价格测试的首选标的。")
    elif category == "选品":
        if top_categories:
            tips.append(f"优先加深{top_categories[0]['name']}品类（占比 {top_categories[0]['share']}%），新增 2-3 个 SKU 承接需求。")
        if slow:
            tips.append(f"同时清理 {slow[0]['name']} 等 {len(slow)} 个滞销商品，给新品腾出货架与资金。")

    if base.get("risks"):
        lines.append("**需要注意的点**")
        lines.extend(f"- {item}" for item in base["risks"][:3])
        lines.append("")

    if tips:
        lines.append("**给你的建议**")
        lines.extend(f"- {item}" for item in tips)
        lines.append("")

    lines.append("**接下来可以怎么做**")
    lines.extend(
        f"{index}. {item['title']}：{item['detail']}" for index, item in enumerate(base["actions"][:3], start=1)
    )
    lines.append("")
    lines.append("> 以上回答由本地规则引擎根据经营数据生成。配置 AI_API_KEY 后，可获得更灵活的大模型分析。")

    return {
        "source": "local",
        "model": "本地规则引擎",
        "question": question,
        "free_answer": "\n".join(lines),
    }


# ---------------------------------------------------------------- AI 导购

GUIDE_SORT_FIELDS = {"sales", "price", "rating", "created_at", "review_count"}
GUIDE_HISTORY_TURNS = 8  # 回传给模型的历史消息条数上限


def _normalize_criteria(raw):
    """只保留白名单内的筛选条件，避免模型输出脏字段影响后端查询。"""
    if not isinstance(raw, dict):
        return {}

    criteria = {}

    keyword = raw.get("keyword")
    if isinstance(keyword, str) and keyword.strip() and keyword.strip().lower() not in ("null", "none"):
        criteria["keyword"] = keyword.strip()

    category_id = raw.get("category_id")
    if isinstance(category_id, (int, float)) and not isinstance(category_id, bool) and int(category_id) > 0:
        criteria["category_id"] = int(category_id)

    for key in ("min_price", "max_price", "min_rating"):
        value = raw.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            criteria[key] = float(value)

    sort_by = raw.get("sort_by")
    if isinstance(sort_by, str) and sort_by in GUIDE_SORT_FIELDS:
        criteria["sort_by"] = sort_by

    order = raw.get("order")
    if order in ("asc", "desc"):
        criteria["order"] = order

    return criteria


def _normalize_picks(raw):
    """规整推荐清单，只保留能对上商品 id 的条目。"""
    picks = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        product_id = item.get("product_id")
        if not isinstance(product_id, (int, float)) or isinstance(product_id, bool):
            continue
        picks.append(
            {
                "product_id": int(product_id),
                "reason": (item.get("reason") or "").strip(),
            }
        )
    return picks[:8]


def _strip_code_fence(text):
    """模型偶尔会把最终 JSON 包在代码块里，这里剥掉外壳。"""
    clean = (text or "").strip()
    if clean.startswith("```"):
        parts = clean.split("```")
        if len(parts) >= 2:
            clean = parts[1].strip()
            if clean.lower().startswith("json"):
                clean = clean[4:].strip()
    return clean


# 模型偶尔把工具调用序列化成特殊标记混进正文（如 DeepSeek 的 <｜｜DSML｜｜ ...>）
TOOL_MARKUP_RE = re.compile(r"DSML|<\s*[｜|]|</?[a-zA-Z_]*invoke\b", re.I)


def _sanitize_reply(text):
    """清掉正文里残留的工具调用标记，避免把乱码显示给买家。

    标记之后的内容基本都是工具参数（而非给人看的回答），所以直接截断丢弃。
    """
    clean = _strip_code_fence(text)
    if not clean:
        return ""
    hit = TOOL_MARKUP_RE.search(clean)
    if hit:
        clean = clean[: hit.start()].strip()
    # 截断后只剩标点或极短碎片时视为无效，交给上层重试或降级
    return clean if len(re.sub(r"[\s，。、,.:：;；\-*#>|`]+", "", clean)) >= 4 else ""


GUIDE_MAX_STEPS = 6


def _pick_ids_from_searches(search_calls, limit=3):
    """模型没给结构化 picks 时的兜底：直接采用它检索到的真实商品。

    这样即便模型最后一轮没按格式收口，商品列表也仍然是真实数据、不会是空的。
    """
    for call in reversed(search_calls):
        products = call["result"].get("products") or []
        if products:
            return [
                {"product_id": item["id"], "reason": f"¥{item.get('price')}｜评分 {item.get('rating')}"}
                for item in products[:limit]
            ]
    return []


def _primary_criteria(search_calls, picks):
    """挑出「主要那次检索」的条件，让前端筛选标签与商品列表保持一致。

    AI 为了给建议常常会检索多次（先查主需求、再查替代方案）。
    如果直接取最后一次检索的条件，标签就会写成补充检索的条件
    （例如标签写着「数码配件」，列表里却是耳机），前后矛盾。
    这里改为挑「包含最多 AI 推荐商品的那次检索」，它才是回答的主体。
    """
    if not search_calls:
        return {}

    picked_ids = {item["product_id"] for item in picks if item.get("product_id")}
    if picked_ids:
        best = max(
            search_calls,
            key=lambda call: len(
                picked_ids & {item.get("id") for item in (call["result"].get("products") or [])}
            ),
        )
        if picked_ids & {item.get("id") for item in (best["result"].get("products") or [])}:
            return _normalize_criteria(best["args"])

    return _normalize_criteria(search_calls[-1]["args"])


def _summarize_tool_result(name, result):
    """把工具返回结果压缩成一句话，用于给买家展示「AI 到底查了什么」。"""
    if result.get("error"):
        return f"调用失败（{result['error']}）"
    if name == "list_categories":
        return f"得到 {result.get('count', 0)} 个分类"
    if name == "search_products":
        return f"命中 {len(result.get('products') or [])} 件商品"
    if name == "get_product_reviews":
        return f"读取到 {result.get('fetched', 0)} 条评价"
    return "已返回数据"


def _run_guide_agent(history, tools, tool_executor):
    """工具调用循环：模型可以连续查真实数据，直到它认为信息够了再给最终回答。

    返回 (回答文本, 推荐清单, 商品检索记录, 工具调用次数, 工具调用轨迹)。
    轨迹里记下每次调用的工具、参数与结果条数，前端据此展示 AI 的真实检索过程。
    """
    conversation = [{"role": "system", "content": SYSTEM_PROMPT_GUIDE}]
    conversation.extend(history)

    search_calls = []
    tool_trace = []
    final_text = ""
    tool_call_count = 0

    for _ in range(GUIDE_MAX_STEPS):
        message = _request_completion(conversation, temperature=0.3, timeout=90, tools=tools)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            final_text = (message.get("content") or "").strip()
            break

        tool_call_count += len(tool_calls)
        conversation.append(
            {
                "role": "assistant",
                "content": message.get("content") or "",
                "tool_calls": tool_calls,
            }
        )
        for call in tool_calls:
            function = call.get("function") or {}
            name = function.get("name") or ""
            try:
                args = json.loads(function.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            result = tool_executor(name, args) if tool_executor else {"error": "工具不可用"}
            if name == "search_products":
                search_calls.append({"args": args, "result": result})
            tool_trace.append(
                {"tool": name, "args": args, "summary": _summarize_tool_result(name, result)}
            )
            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id") or "",
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    # 步数用尽还没收口：再要一次最终回答，避免把半截的推理过程丢给买家。
    # 这次刻意不传 tools，并明确告知工具已不可用——否则模型会继续尝试调用工具，
    # 把工具调用序列化成特殊标记混进正文（实测出现过 <｜｜DSML｜｜ invoke ...>）。
    if not final_text:
        conversation.append(
            {
                "role": "user",
                "content": (
                    "检索次数已达上限，本轮不能再调用任何工具了。"
                    "请只基于上面工具已经返回的真实数据，现在直接用简体中文给出最终回答，"
                    '并且只输出一个 JSON 对象：{"reply": "...", "picks": [...], '
                    '"reason": "..."}，不要输出任何工具调用相关的内容。'
                ),
            }
        )
        message = _request_completion(conversation, temperature=0.3, timeout=90)
        final_text = (message.get("content") or "").strip()

    data = _extract_json(final_text) or {}
    reply = _sanitize_reply(data.get("reply") or final_text)
    if not reply:
        return "", [], search_calls, tool_call_count, tool_trace

    picks = _normalize_picks(data.get("picks"))
    if not picks:
        # 模型没按格式给 picks（例如只写了散文），就用它真实检索到的商品兜底，
        # 保证商品列表始终来自数据库，不会因为模型收口失败而变成空的
        picks = _pick_ids_from_searches(search_calls)

    return reply, picks, search_calls, tool_call_count, tool_trace


def guide(messages, tools=None, tool_executor=None, profile_text=None, catalog=None):
    """AI 导购入口：带工具调用的 Agent。

    - messages：多轮对话历史 [{"role", "content"}]
    - tools / tool_executor：工具定义与实际执行函数（由路由层注入，本模块不直接依赖数据库）
    - profile_text：买家历史偏好摘要，注入后让推荐「认识人」
    - catalog：仅本地规则兜底路径使用

    未配置 Key 或调用失败时回退到本地规则引擎。
    """
    history = [{"role": "system", "content": profile_text}] if profile_text else []
    for item in (messages or [])[-GUIDE_HISTORY_TURNS:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            history.append({"role": role, "content": content[:1500]})

    fallback_reason = None
    if is_ai_enabled():
        try:
            reply, picks, search_calls, tool_call_count, tool_trace = _run_guide_agent(
                history, tools, tool_executor
            )
            if reply:
                return {
                    "source": "ai",
                    "model": get_ai_config()["model"],
                    "reply": reply,
                    "criteria": _primary_criteria(search_calls, picks),
                    "picks": picks,
                    "query_count": tool_call_count,
                    "tool_trace": tool_trace,
                    "personalized": bool(profile_text),
                }
            fallback_reason = "AI 未返回有效回答，已切换为本地规则引擎"
        except Exception as exc:  # AI 不可用时降级，导购接口不能因此 500
            fallback_reason = str(exc)

    local = local_guide(messages, catalog)
    if fallback_reason:
        local["fallback_reason"] = fallback_reason
    local["personalized"] = bool(profile_text)
    return local


def _local_last_question(messages):
    for item in reversed(messages or []):
        if item.get("role") == "user" and (item.get("content") or "").strip():
            return item["content"].strip()
    return ""


def _local_match_keyword(text, catalog):
    """从买家原话里找出能对上商品名 / 标签 / 分类的词。"""
    best = ""
    for item in catalog:
        name = item.get("name") or ""
        if name and name in text:
            return name
        tokens = re.split(r"[\s/·（）()【】\[\]、,，]+", name)
        tokens.append(item.get("category_name") or "")
        tokens.extend(item.get("tags") or [])
        for token in tokens:
            token = (token or "").strip()
            if len(token) < 2 or token.isdigit():
                continue
            if token in text and len(token) > len(best):
                best = token
    return best


def _local_filter(catalog, criteria):
    def keep(item):
        price = item.get("price") or 0
        if criteria.get("min_price") is not None and price < criteria["min_price"]:
            return False
        if criteria.get("max_price") is not None and price > criteria["max_price"]:
            return False
        if criteria.get("min_rating") is not None and (item.get("rating") or 0) < criteria["min_rating"]:
            return False
        if criteria.get("category_id") is not None and item.get("category_id") != criteria["category_id"]:
            return False
        keyword = criteria.get("keyword")
        if keyword:
            haystack = f"{item.get('name') or ''}{item.get('category_name') or ''}" + "/".join(item.get("tags") or [])
            if keyword not in haystack:
                return False
        return True

    matched = [item for item in catalog if keep(item)]
    sort_key = {"price": "price", "rating": "rating", "sales": "sales"}.get(criteria.get("sort_by"), "sales")
    matched.sort(key=lambda item: item.get(sort_key) or 0, reverse=criteria.get("order") != "asc")
    return matched


def local_guide(messages, catalog):
    """本地规则引擎的导购兜底：用正则和关键词粗略理解需求，再按规则筛选排序。"""
    catalog = catalog or []
    text = _local_last_question(messages)
    criteria = {}

    for pattern in (
        r"(\d+(?:\.\d+)?)\s*元?\s*(?:以内|以下|之内|内|左右)",
        r"不超过\s*(\d+(?:\.\d+)?)",
        r"低于\s*(\d+(?:\.\d+)?)",
        r"预算\s*(?:是|在)?\s*(\d+(?:\.\d+)?)",
    ):
        hit = re.search(pattern, text)
        if hit:
            criteria["max_price"] = float(hit.group(1))
            break

    hit = re.search(r"(\d+(?:\.\d+)?)\s*元?\s*(?:以上|起)", text)
    if hit:
        criteria["min_price"] = float(hit.group(1))

    if any(word in text for word in ("品质", "质量", "好评", "口碑", "评分", "评价好", "耐用")):
        criteria["min_rating"] = 4.3

    if any(word in text for word in ("便宜", "性价比", "低价", "实惠", "划算", "省钱")):
        criteria["sort_by"], criteria["order"] = "price", "asc"
    elif any(word in text for word in ("高端", "最好", "贵一点", "质量最好")):
        criteria["sort_by"], criteria["order"] = "price", "desc"
    elif any(word in text for word in ("热销", "热门", "卖得好", "销量高", "最多人买")):
        criteria["sort_by"], criteria["order"] = "sales", "desc"
    elif criteria.get("min_rating"):
        criteria["sort_by"], criteria["order"] = "rating", "desc"

    keyword = _local_match_keyword(text, catalog)
    if keyword:
        criteria["keyword"] = keyword

    matched = _local_filter(catalog, criteria)

    # 「口碑好」这类词会被翻译成评分硬条件，可能过严：把评分 4.2 的坚果礼盒挡在 4.3 门外。
    # 一旦严格条件筛空就先放宽评分重试，避免明明有合适的商品却回答「没有找到」。
    relaxed_note = ""
    if not matched and criteria.get("min_rating") is not None:
        relaxed = {key: value for key, value in criteria.items() if key != "min_rating"}
        matched = _local_filter(catalog, relaxed)
        if matched:
            criteria = relaxed
            relaxed_note = "（已放宽评分要求）"

    # 放宽评分后依旧没有结果，就退回热销榜：至少给买家可选的商品，并如实说明条件没有完全满足。
    fallback_hot = False
    if not matched:
        matched = _local_filter(catalog, {"sort_by": "sales", "order": "desc"})
        if matched:
            criteria = {"sort_by": "sales", "order": "desc"}
            fallback_hot = True

    labels = []
    if criteria.get("keyword"):
        labels.append(f"关键词「{criteria['keyword']}」")
    if criteria.get("min_price") is not None:
        labels.append(f"价格 ≥ ¥{criteria['min_price']}")
    if criteria.get("max_price") is not None:
        labels.append(f"价格 ≤ ¥{criteria['max_price']}")
    if criteria.get("min_rating") is not None:
        labels.append(f"评分 ≥ {criteria['min_rating']}")
    if criteria.get("sort_by") == "price" and criteria.get("order") == "asc":
        labels.append("按价格从低到高")
    elif criteria.get("sort_by") == "price" and criteria.get("order") == "desc":
        labels.append("按价格从高到低")
    elif criteria.get("sort_by") == "rating":
        labels.append("按评分排序")
    elif criteria.get("sort_by") == "sales":
        labels.append("按销量排序")

    lines = []
    if fallback_hot:
        lines.append("没有找到完全符合你要求的商品，下面是平台当前热销的商品，供你参考：")
        lines.append("")
        for item in matched[:3]:
            lines.append(
                f"- **{item.get('name')}** ¥{item.get('price')}｜评分 {item.get('rating')}｜已售 {item.get('sales')}"
            )
    elif matched:
        lines.append(
            f"**已为你筛选出 {len(matched)} 件商品**{relaxed_note}"
            + (f"（筛选条件：{'、'.join(labels)}）" if labels else "，按销量排序。")
        )
        lines.append("")
        for item in matched[:3]:
            lines.append(
                f"- **{item.get('name')}** ¥{item.get('price')}｜评分 {item.get('rating')}｜已售 {item.get('sales')}"
            )
    else:
        lines.append("平台上暂时没有在售商品，可以稍后再来看看。")

    lines.append("")
    lines.append("> 以上结果由本地规则引擎生成。配置 AI_API_KEY 后可获得更聪明的理解与推荐。")

    return {
        "source": "local",
        "model": "本地规则引擎",
        "reply": "\n".join(lines),
        "criteria": criteria,
        "picks": [
            {"product_id": item["id"], "reason": f"¥{item.get('price')}｜评分 {item.get('rating')}"}
            for item in matched[:3]
        ],
    }
