"""生成统一认证能力清单。

该清单是登录页和管理中心的低敏配置契约，只描述能力、方向和配置状态，
绝不返回 IAM/OA 地址、appId、secret、ticket、token 或健康探测结果。
"""

from django.conf import settings

from iam_integration.config import get_iam_config


CONFIG_VERSION = "auth-config-v1"


def _configured(*names: str) -> bool:
    return all(bool(str(getattr(settings, name, "") or "").strip()) for name in names)


def _internal_targets_configured() -> bool:
    targets = getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {}
    return isinstance(targets, dict) and bool(targets)


def build_auth_config() -> dict:
    """返回匿名可读的认证能力清单，不进行任何外部网络调用。"""

    # IAM 的旧兼容配置有独立默认值；这里仅返回“代码配置可用”，不回显其内容。
    iam_configured = bool(
        str(get_iam_config("IAM_HOST", "") or "").strip()
        and str(get_iam_config("APP_ID", "") or "").strip()
    )
    oa_configured = _configured("OA_BASE_URL", "OA_APP_ID", "OA_APP_SECRET")
    internal_configured = _internal_targets_configured()
    return {
        "contract_version": CONFIG_VERSION,
        "default_provider": "local",
        "session": {
            "enabled": bool(getattr(settings, "UNIFIED_AUTH_SESSION_ENABLED", False)),
            "type": "dms-jwt",
            "endpoint": "/api/auth/session/",
            "providers": ["local", "iam"],
        },
        "providers": [
            {
                "name": "local",
                "label": "本地账号",
                "enabled": True,
                "configured": True,
                "state": "ready",
                "directions": ["login", "logout"],
                "capabilities": ["password", "user_attributes", "logout_local_only"],
            },
            {
                "name": "iam",
                "label": "统一身份认证 IAM",
                "enabled": True,
                "configured": iam_configured,
                "state": "provider_ready" if iam_configured else "configuration_required",
                "directions": ["login", "silent_login", "logout"],
                "capabilities": ["password", "silent_login", "user_attributes", "logout"],
            },
            {
                "name": "oa",
                "label": "泛微 OA",
                "enabled": oa_configured,
                "configured": oa_configured,
                "state": "provider_ready" if oa_configured else "configuration_required",
                "directions": ["inbound_ticket", "logout_local_only"],
                "capabilities": ["ticket_exchange", "browser_entry", "logout_local_only"],
            },
            {
                "name": "internal",
                "label": "DMS 内部票据",
                "enabled": internal_configured,
                "configured": internal_configured,
                "state": "provider_ready" if internal_configured else "configuration_required",
                "directions": ["outbound_ticket", "inbound_ticket"],
                "capabilities": ["target_bound_ticket", "single_use_ticket", "local_session"],
            },
        ],
        "security": {
            "network_probe_performed": False,
            "sensitive_values_included": False,
            "browser_receives_credentials": False,
        },
    }
