"""SSO 接入验证中心的低敏配置检查。"""

import re
from urllib.parse import urlparse

from django.conf import settings

from .models import SsoAppLink


SYSTEM_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
TARGET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")


def _is_http_url(value):
    parsed = urlparse(str(value or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _add_check(checks, code, label, passed, detail):
    checks[code] = {
        "label": label,
        "passed": bool(passed),
        "detail": str(detail or "")[:255],
    }


def _internal_target_config(target):
    targets = dict(getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {})
    entry = targets.get(target)
    if isinstance(entry, str):
        entry = {"landing": entry}
    entry = dict(entry or {})
    has_secret = bool(str(entry.get("secret") or entry.get("shared_secret") or "").strip())
    if not has_secret and not getattr(settings, "INTERNAL_SSO_REQUIRE_TARGET_SECRET", False):
        has_secret = bool(str(getattr(settings, "INTERNAL_SSO_SHARED_SECRET", "") or "").strip())
    return {
        "registered": bool(entry),
        "landing": _is_http_url(entry.get("landing")),
        "introspect": _is_http_url(entry.get("introspect")),
        "secret": has_secret,
    }


def _base_checks(link):
    checks = {}
    _add_check(checks, "name", "系统名称", bool(str(link.name or "").strip()), "已填写" if link.name else "未填写")
    system_code = str(link.system_code or "").strip()
    _add_check(
        checks,
        "system_code",
        "系统标识",
        bool(system_code and SYSTEM_CODE_RE.fullmatch(system_code)),
        "格式正确" if system_code and SYSTEM_CODE_RE.fullmatch(system_code) else "未填写或格式不合法",
    )
    _add_check(
        checks,
        "entry_url",
        "入口地址",
        _is_http_url(link.url),
        "地址格式正确" if _is_http_url(link.url) else "必须是 HTTP(S) 地址",
    )
    owner_ready = bool(str(link.owner_name or "").strip() and str(link.owner_department or "").strip())
    _add_check(checks, "owner", "负责人和责任部门", owner_ready, "已登记" if owner_ready else "负责人和责任部门至少缺一项")
    if link.health_check_url:
        _add_check(
            checks,
            "health_url",
            "健康检查地址",
            _is_http_url(link.health_check_url),
            "地址格式正确" if _is_http_url(link.health_check_url) else "必须是 HTTP(S) 地址",
        )
    else:
        _add_check(checks, "health_url", "健康检查地址", False, "未登记健康检查地址")

    mode = str(link.access_mode or "link")
    target_id = str(link.iam_target_system_id or "").strip()
    if mode == "internal":
        target = target_id[len("internal:"):].strip() if target_id.startswith("internal:") else ""
        _add_check(
            checks,
            "internal_target",
            "内部 SSO target",
            bool(target and TARGET_RE.fullmatch(target)),
            "格式正确" if target and TARGET_RE.fullmatch(target) else "必须填写 internal:<target>",
        )
    elif mode == "iam":
        _add_check(checks, "iam_app_id", "IAM appId", bool(target_id), "已登记" if target_id else "未登记 IAM appId")
    elif mode == "oa":
        if link.release_state == "sso":
            _add_check(checks, "oa_app_id", "OA 应用标识", bool(link.oa_app_id), "已登记" if link.oa_app_id else "可免密发布前必须登记 OA 应用标识")
            _add_check(checks, "oa_ticket_url", "OA Ticket 地址", _is_http_url(link.getticket_url), "地址格式正确" if _is_http_url(link.getticket_url) else "可免密发布前必须登记 Ticket 地址")
    elif mode == "link":
        _add_check(checks, "protocol", "认证协议", link.release_state != "sso", "普通链接不进入免密发布")
    else:
        _add_check(checks, "protocol", "认证协议", False, "未识别的接入方式")

    publish_ready = link.release_state != "sso" or (
        link.access_mode in {"iam", "internal"} and link.verification_status == "verified"
    )
    _add_check(
        checks,
        "publish_gate",
        "发布门槛",
        publish_ready,
        "满足当前发布规则" if publish_ready else "可免密发布必须完成真实验证并使用 IAM/内部票据",
    )
    return checks


def run_registration_checks(link, level="l0"):
    """运行不发起外部登录的配置检查；真实用户验收必须由管理员单独登记。"""

    level = str(level or "l0").lower()
    if level not in {"l0", "l1"}:
        raise ValueError("只支持 l0 或 l1 自动检查")

    checks = _base_checks(link)
    if level == "l1":
        mode = str(link.access_mode or "link")
        target_id = str(link.iam_target_system_id or "").strip()
        if mode == "internal":
            target = target_id[len("internal:"):].strip() if target_id.startswith("internal:") else ""
            config = _internal_target_config(target) if target else {}
            _add_check(checks, "target_registry", "内部目标白名单", config.get("registered"), "服务端已登记" if config.get("registered") else "服务端未登记 target")
            _add_check(checks, "target_landing", "内部落地地址", config.get("landing"), "已配置" if config.get("landing") else "未配置或地址无效")
            _add_check(checks, "target_introspect", "内部换身份地址", config.get("introspect"), "已配置" if config.get("introspect") else "未配置或地址无效")
            _add_check(checks, "target_secret", "目标独立密钥", config.get("secret"), "已配置" if config.get("secret") else "未配置")
            protocol_applicable = True
        elif mode == "iam":
            protocol_applicable = bool(target_id)
            _add_check(checks, "iam_protocol", "IAM 协议配置", protocol_applicable, "已登记 appId，真实换票需使用测试账号验收" if protocol_applicable else "缺少 IAM appId")
        elif mode == "oa":
            protocol_applicable = bool(link.oa_app_id and _is_http_url(link.getticket_url))
            _add_check(checks, "oa_protocol", "OA Ticket 协议配置", protocol_applicable, "已登记 OA 参数，真实 Ticket 需在 OA 环境验收" if protocol_applicable else "缺少 OA 应用标识或 Ticket 地址")
        else:
            protocol_applicable = False
            _add_check(checks, "protocol_applicable", "协议检查适用性", False, "普通链接不执行 SSO 协议检查")
    else:
        protocol_applicable = True

    passed = all(item["passed"] for item in checks.values())
    if level == "l1" and not protocol_applicable:
        result = "pending"
        summary = "当前应用未配置可执行的 SSO 协议，等待选择接入路线"
    else:
        result = "passed" if passed else "failed"
        summary = (
            "静态配置检查通过；仍需真实用户验收"
            if result == "passed" and level == "l1"
            else "配置检查通过"
            if result == "passed"
            else "存在需要治理的配置项"
        )
    return {
        "level": level,
        "result": result,
        "summary": summary,
        "checks": checks,
    }
