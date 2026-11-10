"""内置文章列表的初始配置契约；运行配置仍由数据库类型定义承载。"""

ARTICLE_LIST_SCHEMA = {
    "dataSource": {
        "type": "enum", "label": "内容来源",
        "items": ["inform_notic", "inform_bulletin", "daily_tips"],
        "default": "inform_notic", "userEditable": True,
    },
    "count": {
        "type": "int", "label": "每批加载条数", "default": 8,
        "min": 1, "max": 20, "userEditable": True,
        "note": "每次请求最多 20 条；与列表显示高度独立。",
    },
    "compact": {"type": "bool", "label": "紧凑模式", "default": True, "userEditable": True},
    "maxHeight": {
        "type": "int", "label": "列表最大高度（像素）", "default": 240,
        "min": 120, "max": 600, "userEditable": True,
        "note": "内容超过该高度时在卡片内部滚动。",
    },
}
