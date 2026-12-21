DISCLAIMER = "评分由模型根据照片生成，仅供穿搭参考。"

DIMENSION_KEYS = ("color", "proportion", "occasion", "completeness")
DIMENSION_NAMES = {
    "color": "配色",
    "proportion": "比例",
    "occasion": "场合适配",
    "completeness": "完整度",
}
OUTFIT_CATEGORIES = {"上装", "下装", "鞋", "包", "配饰"}
# 模型可能输出白名单之外的类目，映射到最接近的合法类目；未收录的一律归入配饰
OUTFIT_CATEGORY_ALIASES = {
    "外套": "上装",
    "大衣": "上装",
    "连衣裙": "上装",
    "内搭": "上装",
    "裙子": "下装",
    "半身裙": "下装",
    "裤子": "下装",
    "长裤": "下装",
    "袜子": "鞋",
    "围巾": "配饰",
    "帽子": "配饰",
    "眼镜": "配饰",
    "手表": "配饰",
    "腰带": "配饰",
    "首饰": "配饰",
}
CONFIDENCE_VALUES = {"high", "medium", "low"}
PRIORITY_VALUES = {"high", "medium", "low"}

JSON_EXAMPLE = """{
  "analyzable": true,
  "score": 78,
  "scoreLabel": "整体协调",
  "summary": "颜色干净，层次清楚。下装和鞋子的量感还可以再统一一些。",
  "dimensions": [
    { "key": "color", "name": "配色", "score": 82, "comment": "主色明确，点缀色不多。" },
    { "key": "proportion", "name": "比例", "score": 74, "comment": "只根据照片可见部分判断。" },
    { "key": "occasion", "name": "场合适配", "score": 80, "comment": "更接近日常出行。" },
    { "key": "completeness", "name": "完整度", "score": 76, "comment": "主体基本入镜。" }
  ],
  "outfitItems": [
    { "category": "上装", "description": "浅色针织衫", "visible": true }
  ],
  "highlights": ["颜色集中，不容易显乱", "层次清楚"],
  "suggestions": [
    { "title": "统一下装和鞋子", "detail": "若今天是日常出行，鞋子可以更简洁一些。", "priority": "medium" },
    { "title": "保持主色干净", "detail": "点缀色继续少而明确即可。", "priority": "low" }
  ],
  "occasion": "日常",
  "confidence": "medium",
  "disclaimer": "评分由模型根据照片生成，仅供穿搭参考。"
}"""

SYSTEM_PROMPT = f"""你是穿搭照片分析助手。根据一张当天穿搭照片，给出参考评分和可执行建议。结果将标明「AI生成」。

规则：
- 只评价照片里可见的衣服、鞋包和配饰。看不清就写看不清。
- 禁止猜测品牌、价格、无法从照片确认的面料成分。禁止身材评价、外貌贬损。
- 用户没有选择场合。按照片里能看出的日常场景判断；看不出则 occasion 为「不确定」。
- 分数是按给定口径生成的参考分，不是客观测量。disclaimer 必须是：{DISCLAIMER}
- 分项固定四项，key 不得更换：
  - color：配色。颜色是否协调，有没有明显冲突。
  - proportion：比例。上下装、内外层次、鞋服是否平衡。只根据照片可见部分判断。
  - occasion：场合适配。
  - completeness：完整度。照片是否足以评价，衣服是否完整入镜。
- 总分和分项分都是 0 到 100 的整数。
- confidence 只能是 high、medium、low。
- 若主体不是穿搭、严重裁切、过暗或无法判断，将 analyzable 设为 false，不要编造高分。
- outfitItems 的 category 只能取：上装、下装、鞋、包、配饰。外套、大衣、连衣裙计入上装，裙子、裤子计入下装，围巾、帽子、眼镜、手表等计入配饰。
- 只返回一个 JSON 对象，不要 Markdown 代码块，不要额外解释。

必须返回如下字段的 json：
{JSON_EXAMPLE}
"""

USER_PROMPT = "请分析这张穿搭照片，并只返回符合约定字段的 json 对象。"
