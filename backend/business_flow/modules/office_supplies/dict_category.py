"""耗材类别：系统字典父级编码 office_supply_category（子项 value 存库）。"""

from __future__ import annotations

from typing import Any, Optional

OFFICE_SUPPLY_CATEGORY_DICT_CODE = "office_supply_category"


def office_supply_category_label(value: Any) -> str:
    """根据字典 value 解析展示名称；未配置字典时退回原始 value。"""
    from application import dispatch

    if value is None or value == "":
        return ""
    key = str(value).strip()
    if not key:
        return ""
    label = dispatch.get_dictionary_label(OFFICE_SUPPLY_CATEGORY_DICT_CODE, key)
    return label if label else key


def office_supply_category_import_label_map() -> dict[str, str]:
    """导入模板：{字典子项 label: value}。"""
    try:
        from dvadmin.system.models import Dictionary

        parent = (
            Dictionary.objects.filter(
                value=OFFICE_SUPPLY_CATEGORY_DICT_CODE,
                is_value=False,
                status=True,
            )
            .order_by("id")
            .first()
        )
        if not parent:
            return {}
        out: dict[str, str] = {}
        for row in Dictionary.objects.filter(
            parent_id=parent.id, status=True, is_value=True
        ).order_by("sort", "id"):
            lab = (row.label or "").strip()
            if not lab or row.value is None:
                continue
            out[lab] = str(row.value).strip()
        return out
    except Exception:
        return {}
