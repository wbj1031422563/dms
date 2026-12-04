"""SSO 应用登记册与服务端内部目标配置的一致性检查。

这里只返回低敏治理信息：目标编码、缺失项和状态，不返回 landing、
introspect、secret 或任何上游响应。数据库中的应用登记和部署环境中的
INTERNAL_SSO_TARGETS 是两份必要但不同的配置，本模块负责把它们对齐成一份
可展示、可测试的报告。
"""

import re

from django.conf import settings

from .models import SsoAppLink


TARGET_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")


def _is_http_url(value):
    value = str(value or "").strip().lower()
    return value.startswith(("http://", "https://"))


def _entry(raw_entry):
    if isinstance(raw_entry, str):
        return {"landing": raw_entry}
    if isinstance(raw_entry, dict):
        return dict(raw_entry)
    return {}


def _secret_configured(entry, *, shared_secret, require_target_secret):
    target_secret = str(entry.get("secret") or entry.get("shared_secret") or "").strip()
    return bool(target_secret or (shared_secret and not require_target_secret))


def _target_status(target, raw_entry, *, shared_secret, require_target_secret):
    entry = _entry(raw_entry)
    issues = []
    if not isinstance(raw_entry, (str, dict)):
        issues.append("目标配置格式错误")

    if not TARGET_PATTERN.fullmatch(target or ""):
        issues.append("target 格式错误")

    landing_configured = _is_http_url(entry.get("landing"))
    introspect_configured = _is_http_url(entry.get("introspect"))
    secret_configured = _secret_configured(
        entry,
        shared_secret=shared_secret,
        require_target_secret=require_target_secret,
    )
    if not landing_configured:
        issues.append("缺少 landing 地址")
    if not introspect_configured:
        issues.append("缺少 introspect 地址")
    if not secret_configured:
        issues.append("缺少目标密钥")

    if issues:
        status = "invalid" if any(item.endswith("格式错误") for item in issues) else "incomplete"
    else:
        status = "ready"
    return {
        "target": target,
        "status": status,
        "landing_configured": landing_configured,
        "introspect_configured": introspect_configured,
        "secret_configured": secret_configured,
        "standalone_enabled": bool(entry.get("standalone_enabled") is True and secret_configured),
        "issues": issues,
    }


def build_internal_sso_alignment():
    """返回应用登记册与 INTERNAL_SSO_TARGETS 的低敏对齐报告。"""

    raw_targets = getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {}
    raw_targets = raw_targets if isinstance(raw_targets, dict) else {}
    shared_secret = str(getattr(settings, "INTERNAL_SSO_SHARED_SECRET", "") or "").strip()
    require_target_secret = bool(getattr(settings, "INTERNAL_SSO_REQUIRE_TARGET_SECRET", False))

    target_rows = {}
    for raw_target, raw_entry in raw_targets.items():
        target = str(raw_target or "").strip()
        target_rows[target] = _target_status(
            target,
            raw_entry,
            shared_secret=shared_secret,
            require_target_secret=require_target_secret,
        )

    apps = list(
        SsoAppLink.objects.filter(access_mode="internal")
        .only("id", "name", "system_code", "iam_target_system_id")
        .order_by("sort", "id")
    )
    app_rows = []
    referenced_targets = set()
    invalid_apps = 0
    missing_apps = 0
    matched_apps = 0
    incomplete_apps = 0

    for app in apps:
        raw_target = str(app.iam_target_system_id or "").strip()
        target = raw_target[len("internal:"):].strip() if raw_target.startswith("internal:") else ""
        issues = []
        if not target or not TARGET_PATTERN.fullmatch(target):
            issues.append("认证目标必须是 internal:<target>")
            invalid_apps += 1
            status = "invalid"
        elif target not in target_rows:
            issues.append("服务端未登记该 target")
            missing_apps += 1
            status = "missing"
            referenced_targets.add(target)
        else:
            referenced_targets.add(target)
            target_status = target_rows[target]
            issues.extend(target_status["issues"])
            if target_status["status"] == "ready":
                matched_apps += 1
                status = "aligned"
            else:
                incomplete_apps += 1
                status = "incomplete"

        if status == "invalid":
            next_actions = ["补齐 internal:<target>"]
        elif status == "missing":
            next_actions = ["在服务端 INTERNAL_SSO_TARGETS 中登记该 target"]
        elif status == "incomplete":
            next_actions = ["补齐 landing、introspect 和目标密钥"]
        else:
            next_actions = []
        app_rows.append({
            "id": app.id,
            "name": app.name,
            "system_code": app.system_code,
            "target": target,
            "status": status,
            "issues": issues,
            "next_actions": next_actions,
        })

    unused_targets = sorted(set(target_rows) - referenced_targets)
    if not apps and not target_rows:
        overall = "not_configured"
    elif invalid_apps or missing_apps or incomplete_apps:
        overall = "mismatch"
    elif apps and matched_apps == len(apps):
        overall = "aligned"
    else:
        overall = "unused_targets"

    return {
        "status": overall,
        "status_label": {
            "not_configured": "尚未配置",
            "aligned": "配置已对齐",
            "mismatch": "存在配置不一致",
            "unused_targets": "存在未使用目标",
        }.get(overall, overall),
        "require_target_secret": require_target_secret,
        "target_count": len(target_rows),
        "registered_apps": len(apps),
        "matched_apps": matched_apps,
        "missing_apps": missing_apps,
        "invalid_apps": invalid_apps,
        "incomplete_apps": incomplete_apps,
        "unused_targets": unused_targets,
        "targets": list(target_rows.values()),
        "apps": app_rows,
        "sensitive_values_included": False,
    }
