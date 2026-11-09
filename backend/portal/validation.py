"""门户个人配置的边界校验。

个人首页的编辑请求来自浏览器，不能把布局和组件配置直接写入数据库。
这里集中约束槽位、栅格范围和 WidgetType config_schema，管理员模板实例和
个人自助组件共用同一套配置边界，避免前后端及两类入口口径分叉。
"""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import ValidationError

from portal.schema import validate_schema_definition


MAX_LAYOUT_ITEMS = 100
MAX_SORT = 9999
MAX_GRID_Y = 9999
MAX_GRID_H = 100
MAX_CONFIG_KEYS = 24
MAX_ARRAY_ITEMS = 100
MAX_STRING_LENGTH = 255


def page_slots(page) -> set[str]:
    """取页面声明的合法槽位；空配置时返回空集合，避免接受任意字符串。"""

    config = page.layout_config or {}
    slots = config.get("slots", []) if isinstance(config, dict) else []
    return {
        str(item.get("flag"))
        for item in slots
        if isinstance(item, dict) and item.get("flag")
    }


def validate_layout_values(values: dict[str, Any], *, page=None) -> dict[str, Any]:
    """校验并返回个人布局字段。

    slot 模式和 grid 模式字段同时存在于模型中，但每个字段都必须满足
    明确范围；x+w 不能超过 12 列，避免前端被异常数据撑破。
    """

    slot = values.get("slot")
    if slot not in (None, ""):
        if not isinstance(slot, str) or len(slot) > 32:
            raise ValidationError({"slot": "槽位标识不合法"})
        if page is not None and slot not in page_slots(page):
            raise ValidationError({"slot": f"槽位 {slot} 不属于当前门户页面"})

    hidden = values.get("hidden")
    if hidden is not None and not isinstance(hidden, bool):
        raise ValidationError({"hidden": "必须是布尔值"})

    sort = values.get("sort")
    if sort is not None and (isinstance(sort, bool) or not isinstance(sort, int) or not 0 <= sort <= MAX_SORT):
        raise ValidationError({"sort": f"排序必须是 0~{MAX_SORT} 的整数"})

    for field, minimum, maximum in (
        ("x", 0, 11),
        ("y", 0, MAX_GRID_Y),
        ("w", 1, 12),
        ("h", 1, MAX_GRID_H),
    ):
        value = values.get(field)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum
        ):
            raise ValidationError({field: f"{field} 必须是 {minimum}~{maximum} 的整数"})

    x, width = values.get("x"), values.get("w")
    if x is not None and width is not None and x + width > 12:
        raise ValidationError({"w": "栅格宽度超出 12 列布局"})
    return values


def _validate_scalar(name: str, value: Any, field_schema: dict[str, Any]) -> None:
    field_type = field_schema.get("type")
    if field_type == "bool" and not isinstance(value, bool):
        raise ValidationError({name: "必须是布尔值"})
    if field_type == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError({name: "必须是整数"})
        # count/interval 等字段统一给出保守上限，避免个人配置制造大查询或高频刷新。
        minimum = field_schema.get("min", 500 if name == "interval" else 1)
        maximum = field_schema.get("max", 60000 if name == "interval" else 50)
        if isinstance(minimum, bool) or not isinstance(minimum, int):
            minimum = 500 if name == "interval" else 1
        if isinstance(maximum, bool) or not isinstance(maximum, int):
            maximum = 60000 if name == "interval" else 50
        minimum = max(minimum, 0)
        maximum = min(maximum, 60000 if name == "interval" else 1000)
        if not minimum <= value <= maximum:
            raise ValidationError({name: f"必须是 {minimum}~{maximum} 的整数"})
    elif field_type in ("string", "textarea", "url"):
        if not isinstance(value, str) or len(value) > MAX_STRING_LENGTH:
            raise ValidationError({name: f"必须是长度不超过 {MAX_STRING_LENGTH} 的文本"})
        lowered = value.strip().lower()
        if lowered.startswith(("javascript:", "data:", "vbscript:")):
            raise ValidationError({name: "不允许使用脚本或数据协议"})
        if (field_type == "url" or name.lower().endswith("href")) and value and not value.startswith(("/", "https://")):
            raise ValidationError({name: "链接只允许站内路径或 HTTPS 地址"})
    elif field_type == "json":
        if not isinstance(value, dict) or len(value) > MAX_CONFIG_KEYS:
            raise ValidationError({name: f"必须是最多 {MAX_CONFIG_KEYS} 个字段的 JSON 对象"})
    elif field_type == "enum":
        options = field_schema.get("items", [])
        allowed = [item.get("value") if isinstance(item, dict) else item for item in options]
        if value not in allowed:
            raise ValidationError({name: "不在组件允许的选项范围内"})


def validate_widget_config(widget_type, config: Any) -> dict[str, Any]:
    """按 WidgetType 的 schema 校验组件配置，不接受未知字段。"""

    if config in (None, ""):
        config = {}
    if not isinstance(config, dict):
        raise ValidationError({"config": "组件配置必须是 JSON 对象"})
    if len(config) > MAX_CONFIG_KEYS:
        raise ValidationError({"config": f"组件配置最多 {MAX_CONFIG_KEYS} 个字段"})

    schema = validate_schema_definition(widget_type.config_schema or {})
    unknown = sorted(set(config) - set(schema))
    if unknown:
        raise ValidationError({"config": f"不允许的组件配置字段：{', '.join(unknown)}"})

    supported_types = {"bool", "int", "string", "textarea", "url", "enum", "array", "json"}
    for name, field_schema in schema.items():
        if not isinstance(field_schema, dict) or field_schema.get("type") not in supported_types:
            raise ValidationError({"config": f"组件字段 {name} 的 schema 类型不支持"})
        if field_schema.get("required") and name not in config and "default" not in field_schema:
            raise ValidationError({name: "该配置项不能为空"})
        if name not in config:
            continue
        value = config[name]
        if not isinstance(field_schema, dict):
            raise ValidationError({"config": f"组件字段 {name} 的 schema 配置错误"})
        if field_schema.get("type") == "array":
            min_items = field_schema.get("minItems", 0)
            max_items = field_schema.get("maxItems", MAX_ARRAY_ITEMS)
            if isinstance(min_items, bool) or not isinstance(min_items, int):
                min_items = 0
            if isinstance(max_items, bool) or not isinstance(max_items, int):
                max_items = MAX_ARRAY_ITEMS
            max_items = min(max_items, MAX_ARRAY_ITEMS)
            if not isinstance(value, list) or not min_items <= len(value) <= max_items:
                raise ValidationError({name: f"必须是最多 {MAX_ARRAY_ITEMS} 项的数组"})
            items = field_schema.get("items")
            allowed = (
                [item.get("value") if isinstance(item, dict) else item for item in items]
                if isinstance(items, list)
                else None
            )
            for item in value:
                if allowed is not None and item not in allowed:
                    raise ValidationError({name: "数组包含不允许的选项"})
                if items == "int" and (isinstance(item, bool) or not isinstance(item, int)):
                    raise ValidationError({name: "数组项必须是整数"})
                if items == "string" and (not isinstance(item, str) or len(item) > MAX_STRING_LENGTH):
                    raise ValidationError({name: "数组项必须是短文本"})
            continue
        _validate_scalar(name, value, field_schema)
    return config


def validate_user_widget_config(widget_type, config: Any) -> dict[str, Any]:
    """兼容旧调用名；个人组件与管理员实例共用同一配置校验。"""

    return validate_widget_config(widget_type, config)
