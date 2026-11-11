"""门户模板结构缓存。

缓存边界只到页面与模板实例：不缓存用户可见结果、个人布局、个人组件或组件业务数据。
缓存失效以页面级 revision 为主，TTL 作为跨进程/异常写入场景下的最终兜底。
"""

import copy

from django.core.cache import cache

from portal.models import PortalWidgetInstance

TEMPLATE_CACHE_TIMEOUT = 30
REVISION_KEY_PREFIX = "portal:template-revision:"
TEMPLATE_KEY_PREFIX = "portal:template:v2:"


def _revision_key(page_id):
    return f"{REVISION_KEY_PREFIX}{page_id}"


def _template_key(page_id, revision):
    return f"{TEMPLATE_KEY_PREFIX}{page_id}:{revision}"


def _cache_get(key, default=None):
    try:
        return cache.get(key, default)
    except Exception:
        # 本地无 Redis 时门户仍可正常访问，只是退化为实时查询。
        return default


def _cache_set(key, value, timeout):
    try:
        cache.set(key, value, timeout=timeout)
    except Exception:
        return


def _current_revision(page_id):
    key = _revision_key(page_id)
    revision = _cache_get(key)
    if revision is not None:
        try:
            return int(revision)
        except (TypeError, ValueError):
            pass
    try:
        if cache.add(key, 1, timeout=None):
            return 1
        return int(cache.get(key, 1))
    except Exception:
        return 1


def invalidate_portal_template(page_id):
    """推进页面模板 revision，旧缓存自然失效，不删除其他页面的缓存。"""

    if not page_id:
        return
    key = _revision_key(page_id)
    try:
        cache.incr(key)
    except ValueError:
        try:
            cache.add(key, 1, timeout=None)
        except Exception:
            return
    except Exception:
        return


def _build_template(page):
    instances = (
        PortalWidgetInstance.objects.filter(page=page, status__in=[1, 2])
        .select_related("widget_type")
        .prefetch_related("target_dept", "target_role")
    )
    serialized_instances = []
    for instance in instances:
        widget_type = instance.widget_type
        serialized_instances.append(
            {
                "id": instance.id,
                "title": instance.title,
                "chrome": copy.deepcopy(instance.chrome or {}),
                "config": copy.deepcopy(instance.config or {}),
                "bound_contract": copy.deepcopy(instance.bound_contract),
                "data_adapter": instance.data_adapter,
                "scope_type": instance.scope_type,
                "target_dept_ids": [item.id for item in instance.target_dept.all()],
                "target_role_ids": [item.id for item in instance.target_role.all()],
                "slot": instance.slot,
                "sort": instance.sort,
                "x": instance.x,
                "y": instance.y,
                "w": instance.w,
                "h": instance.h,
                "status": instance.status,
                "widget_type": {
                    "code": widget_type.code,
                    "status": 0 if widget_type.is_deleted else widget_type.status,
                    "config_schema": copy.deepcopy(widget_type.config_schema or {}),
                    "default_chrome": copy.deepcopy(widget_type.default_chrome or {}),
                },
            }
        )

    return {
        "page": {
            "code": page.code,
            "name": page.name,
            "layoutMode": page.layout_mode,
            "layoutConfig": copy.deepcopy(page.layout_config or {}),
            "bgcolor": page.bgcolor,
            "styleid": page.styleid,
            "isRememberTab": page.is_remember_tab,
        },
        "instances": serialized_instances,
    }


def get_portal_template(page):
    """读取页面模板结构，缓存故障时自动回退实时查询。"""

    revision = _current_revision(page.id)
    key = _template_key(page.id, revision)
    cached = _cache_get(key)
    if cached is not None:
        return copy.deepcopy(cached)

    template = _build_template(page)
    _cache_set(key, template, TEMPLATE_CACHE_TIMEOUT)
    return template
