"""受控低代码 Schema 定义校验。

Schema 是门户组件和后续子系统表单共用的配置契约。这里校验的是“定义本身”，
portal.validation 再校验用户提交的具体配置值；两层都不能只依赖前端。
"""

from __future__ import annotations

import re
from typing import Any

from rest_framework.exceptions import ValidationError


SUPPORTED_SCHEMA_TYPES = {
    "bool",
    "int",
    "string",
    "textarea",
    "url",
    "enum",
    "array",
    "json",
}
SCHEMA_FIELD_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
SCHEMA_MAX_FIELDS = 24
SCHEMA_MAX_OPTIONS = 100
SCHEMA_MAX_TEXT = 255
SCHEMA_MAX_INT = 60000
SCHEMA_KEYS = {
    "type",
    "label",
    "note",
    "description",
    "placeholder",
    "default",
    "required",
    "min",
    "max",
    "minItems",
    "maxItems",
    "items",
    "visibleWhen",
    "userEditable",
}


def _schema_error(field: str, message: str):
    raise ValidationError({field: message})


def _validate_option_items(field: str, items: Any, *, require_nonempty: bool = False) -> None:
    if not isinstance(items, list) or len(items) > SCHEMA_MAX_OPTIONS or (require_nonempty and not items):
        _schema_error(field, f"选项必须是最多 {SCHEMA_MAX_OPTIONS} 项的数组")
    for item in items:
        if isinstance(item, dict):
            if "value" not in item or "label" not in item:
                _schema_error(field, "对象选项必须同时包含 value 和 label")
            if not isinstance(item["value"], (str, int, bool)):
                _schema_error(field, "选项 value 只能是文本、整数或布尔值")
            if not isinstance(item["label"], str) or len(item["label"]) > SCHEMA_MAX_TEXT:
                _schema_error(field, "选项 label 不合法")
        elif not isinstance(item, (str, int, bool)):
            _schema_error(field, "选项只能是文本、整数、布尔值或 value/label 对象")


def _validate_default(field: str, value: Any, definition: dict[str, Any]) -> None:
    field_type = definition["type"]
    if field_type == "bool" and not isinstance(value, bool):
        _schema_error(field, "bool 类型默认值必须是布尔值")
    elif field_type == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            _schema_error(field, "int 类型默认值必须是整数")
        minimum = definition.get("min", 0)
        maximum = definition.get("max", SCHEMA_MAX_INT)
        if not minimum <= value <= maximum:
            _schema_error(field, "int 类型默认值超出定义范围")
    elif field_type in {"string", "textarea", "url"}:
        if not isinstance(value, str) or len(value) > SCHEMA_MAX_TEXT:
            _schema_error(field, "文本类型默认值不合法")
        if field_type == "url" and value and not value.startswith(("/", "https://")):
            _schema_error(field, "url 类型默认值只允许站内路径或 HTTPS")
    elif field_type == "enum":
        options = definition.get("items", [])
        values = [item.get("value") if isinstance(item, dict) else item for item in options]
        if not any(value == option for option in values):
            _schema_error(field, "enum 类型默认值不在选项中")
    elif field_type == "array":
        if not isinstance(value, list):
            _schema_error(field, "array 类型默认值必须是数组")
        items = definition.get("items")
        if items == "int" and any(isinstance(item, bool) or not isinstance(item, int) for item in value):
            _schema_error(field, "array 类型默认值必须全部是整数")
        if items == "string" and any(not isinstance(item, str) for item in value):
            _schema_error(field, "array 类型默认值必须全部是文本")
        if isinstance(items, list):
            options = [item.get("value") if isinstance(item, dict) else item for item in items]
            if any(not any(item == option for option in options) for item in value):
                _schema_error(field, "array 类型默认值包含不允许的选项")
    elif field_type == "json":
        if not isinstance(value, dict):
            _schema_error(field, "json 类型默认值必须是对象")


def _validate_visible_when(field: str, condition: Any) -> None:
    if not isinstance(condition, dict) or not isinstance(condition.get("field"), str):
        _schema_error(field, "visibleWhen 必须包含 field")
    unknown_keys = sorted(set(condition) - {"field", "equals", "in"})
    if unknown_keys:
        _schema_error(field, f"visibleWhen 包含不支持的属性：{', '.join(unknown_keys)}")
    if "equals" in condition and "in" in condition:
        _schema_error(field, "visibleWhen 不能同时使用 equals 和 in")
    if "in" in condition:
        values = condition["in"]
        if not isinstance(values, list) or len(values) > SCHEMA_MAX_OPTIONS:
            _schema_error(field, f"visibleWhen.in 必须是最多 {SCHEMA_MAX_OPTIONS} 项的数组")


def user_editable_schema(schema: Any) -> dict[str, dict[str, Any]]:
    """返回允许个人组件修改的字段；未显式标记的字段默认不可由用户修改。"""

    if not isinstance(schema, dict):
        return {}
    return {
        name: definition
        for name, definition in schema.items()
        if isinstance(definition, dict) and definition.get("userEditable") is True
    }


def validate_schema_definition(schema: Any) -> dict[str, dict[str, Any]]:
    """校验并返回受控 Schema 定义。"""

    if schema in (None, ""):
        return {}
    if not isinstance(schema, dict):
        _schema_error("config_schema", "Schema 必须是 JSON 对象")
    if len(schema) > SCHEMA_MAX_FIELDS:
        _schema_error("config_schema", f"Schema 最多支持 {SCHEMA_MAX_FIELDS} 个字段")

    for name, definition in schema.items():
        if not isinstance(name, str) or not SCHEMA_FIELD_NAME.fullmatch(name):
            _schema_error("config_schema", f"字段名 {name!s} 不符合命名规则")
        if not isinstance(definition, dict):
            _schema_error(name, "字段定义必须是 JSON 对象")
        unknown_keys = sorted(set(definition) - SCHEMA_KEYS)
        if unknown_keys:
            _schema_error(name, f"字段定义包含不支持的属性：{', '.join(unknown_keys)}")

        field_type = definition.get("type")
        if field_type not in SUPPORTED_SCHEMA_TYPES:
            _schema_error(name, f"字段类型必须是：{', '.join(sorted(SUPPORTED_SCHEMA_TYPES))}")

        for text_key in ("label", "note", "description", "placeholder"):
            value = definition.get(text_key)
            if value is not None and (not isinstance(value, str) or len(value) > SCHEMA_MAX_TEXT):
                _schema_error(name, f"{text_key} 必须是不超过 {SCHEMA_MAX_TEXT} 个字符的文本")

        if "required" in definition and not isinstance(definition["required"], bool):
            _schema_error(name, "required 必须是布尔值")
        if "userEditable" in definition and not isinstance(definition["userEditable"], bool):
            _schema_error(name, "userEditable 必须是布尔值")

        if field_type == "int":
            for key, default in (("min", 0), ("max", SCHEMA_MAX_INT)):
                value = definition.get(key, default)
                if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= SCHEMA_MAX_INT:
                    _schema_error(name, f"{key} 必须是 0~{SCHEMA_MAX_INT} 的整数")
            if definition.get("min", 0) > definition.get("max", SCHEMA_MAX_INT):
                _schema_error(name, "min 不能大于 max")

        if field_type == "enum":
            _validate_option_items(name, definition.get("items", []), require_nonempty=True)
        elif field_type == "array":
            items = definition.get("items")
            if not (items in ("int", "string") or isinstance(items, list)):
                _schema_error(name, "array 的 items 必须是 int、string 或选项数组")
            if isinstance(items, list):
                _validate_option_items(name, items)
            min_items = definition.get("minItems", 0)
            max_items = definition.get("maxItems", SCHEMA_MAX_OPTIONS)
            if any(isinstance(value, bool) or not isinstance(value, int) for value in (min_items, max_items)):
                _schema_error(name, "minItems/maxItems 必须是整数")
            if not 0 <= min_items <= max_items <= SCHEMA_MAX_OPTIONS:
                _schema_error(name, f"数组数量必须在 0~{SCHEMA_MAX_OPTIONS} 范围内")

        if "visibleWhen" in definition:
            _validate_visible_when(name, definition["visibleWhen"])

        if "default" in definition:
            _validate_default(name, definition["default"], definition)

    for name, definition in schema.items():
        condition = definition.get("visibleWhen")
        if condition and condition["field"] not in schema:
            _schema_error(name, f"visibleWhen 引用了不存在的字段 {condition['field']}")
        if condition and condition["field"] == name:
            _schema_error(name, "visibleWhen 不能引用自身")

    return schema
