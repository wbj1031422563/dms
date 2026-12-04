"""生成新系统 SSO 接入契约包。

契约包只包含登记元数据、协议路径、布尔配置状态和低敏检查结果，
不包含 ticket、token、secret、完整异常或目标系统响应正文。
"""

from django.conf import settings

from internal_sso.contract import AUTHORIZE_ENDPOINT
from internal_sso.protocol import AUTHORIZE_PATH
from internal_sso.services import standalone_entry_enabled

from .adapter_contract import build_data_adapter_contract
from .models import SsoAppLink
from .target_alignment import build_internal_sso_alignment
from .verification import run_registration_checks


CONTRACT_VERSION = "sso-onboarding-v1"


def _internal_target(link):
    target_id = str(link.iam_target_system_id or "").strip()
    if not target_id.startswith("internal:"):
        return ""
    return target_id[len("internal:"):].strip()


def _internal_target_status(target):
    targets = dict(getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {})
    entry = targets.get(target)
    if isinstance(entry, str):
        entry = {"landing": entry}
    entry = dict(entry or {})
    shared_secret_ready = bool(str(getattr(settings, "INTERNAL_SSO_SHARED_SECRET", "") or "").strip())
    target_secret_ready = bool(str(entry.get("secret") or entry.get("shared_secret") or "").strip())
    secret_ready = target_secret_ready or (
        shared_secret_ready and not getattr(settings, "INTERNAL_SSO_REQUIRE_TARGET_SECRET", False)
    )
    return {
        "registered": bool(entry),
        "landing_configured": bool(str(entry.get("landing") or "").strip()),
        "introspect_configured": bool(str(entry.get("introspect") or "").strip()),
        "secret_configured": secret_ready,
        "standalone_enabled": standalone_entry_enabled(entry),
    }


def _route_name(access_mode):
    return {
        "internal": "dms-internal-ticket",
        "iam": "iam-bridge",
        "oa": "oa-ticket",
        "link": "direct-link",
    }.get(access_mode, "manual-review")


def _env_token(value):
    """把系统编码转换为稳定的环境变量片段，不返回任何密钥。"""
    value = str(value or "").strip().upper()
    token = "".join(char if char.isalnum() else "_" for char in value)
    return token.strip("_") or "SYSTEM"


def _configuration_template(link, target):
    """生成可交给子系统开发人员的低敏配置模板。"""
    system_code = str(link.system_code or "").strip()
    env_token = _env_token(system_code or target)
    if link.access_mode == "internal":
        return {
            "source_of_truth": ["portal_sso_app_registry", "server_side_secret_config"],
            "required_env_vars": [f"DMS_SSO_{env_token}_SECRET"],
            "secret_ref": f"DMS_SSO_{env_token}_SECRET",
            "server_target": {
                "target": target,
                "landing": "https://<target-host>/sso-ticket",
                "introspect": "https://<target-host>/api/internal-sso/introspect/",
                "secret": f"${{DMS_SSO_{env_token}_SECRET}}",
                "standalone_enabled": False,
            },
            "target_contract": {
                "landing_path": "/sso-ticket",
                "introspect_path": "/api/internal-sso/introspect/",
                "local_session_required": True,
                "browser_must_not_compute_hmac": True,
                "user_master_source": link.user_master_source,
                "api_base_url_registered": bool(str(link.api_base_url or "").strip()),
            },
        }
    return {
        "source_of_truth": ["portal_sso_app_registry", "provider_side_configuration"],
        "required_env_vars": [],
        "secret_ref": "由对应 IAM/OA 管理端配置，不在 DMS 契约中保存",
        "server_target": None,
        "target_contract": {
            "provider": link.access_mode,
            "target_must_support_provider_protocol": True,
            "local_session_required": True,
            "user_master_source": link.user_master_source,
            "api_base_url_registered": bool(str(link.api_base_url or "").strip()),
        },
    }


def build_onboarding_pack(link: SsoAppLink) -> dict:
    """返回可给新系统开发人员使用的低敏接入包。"""

    target = _internal_target(link)
    target_status = _internal_target_status(target) if link.access_mode == "internal" and target else {
        "registered": False,
        "landing_configured": False,
        "introspect_configured": False,
        "secret_configured": False,
        "standalone_enabled": False,
    }
    l0 = run_registration_checks(link, level="l0")
    l1 = run_registration_checks(link, level="l1")
    alignment = build_internal_sso_alignment()
    alignment_row = next(
        (item for item in alignment.get("apps", []) if item.get("id") == link.id),
        None,
    )
    return {
        "contract_version": CONTRACT_VERSION,
        "system": {
            "id": link.id,
            "name": link.name,
            "system_code": link.system_code,
            "target": target,
            "access_mode": link.access_mode,
            "release_state": link.release_state,
            "verification_status": link.verification_status,
            "owner_name": link.owner_name,
            "owner_department": link.owner_department,
            "entry_url": link.url,
            "api_base_url": link.api_base_url,
            "api_status": link.api_status,
            "last_api_message": link.last_api_message,
            "logout_url": link.logout_url,
            "deployment_topology": link.deployment_topology,
            "user_master_source": link.user_master_source,
            "version": link.version,
            "integration_contract_version": link.integration_contract_version,
        },
        "route": {
            "route_mode": _route_name(link.access_mode),
            "portal_launch": "internal-jump" if link.access_mode == "internal" else "direct-or-provider-route",
            "issue_ticket_endpoint": "POST /api/internal-sso/issue-ticket/",
            "introspect_endpoint": "POST /api/internal-sso/introspect/",
            "inbound_exchange_endpoint": "POST /api/internal-sso/sso-ticket-exchange/",
        },
        "internal_target": target_status,
        "configuration": _configuration_template(link, target),
        "configuration_alignment": alignment_row or {
            "status": "not_applicable",
            "issues": [],
            "next_actions": [],
        },
        "standalone_entry": {
            "enabled": target_status["standalone_enabled"],
            "browser_path": f"/#{AUTHORIZE_PATH}",
            "authorize_endpoint": AUTHORIZE_ENDPOINT,
            "requires_browser_bound_state": True,
        } if link.access_mode == "internal" else None,
        "data_adapter": build_data_adapter_contract(link),
        "api_capabilities": {
            "registered": link.capabilities.count(),
            "approved": link.capabilities.filter(review_status="approved").count(),
            "runtime_ready": link.capabilities.filter(
                review_status="approved", is_enabled=True
            ).count(),
            "catalog_endpoint": "/api/sso_capabilities/catalog/",
            "execution_enabled": False,
        },
        "checks": {
            "l0": l0,
            "l1": l1,
        },
        "steps": [
            {"key": "register", "label": "登记系统、负责人和 system_code", "required": True},
            {"key": "target", "label": "确定稳定 target 并完成服务端白名单配置", "required": link.access_mode == "internal"},
            {"key": "adapter", "label": "实现目标系统落地页、后端换票和本地会话", "required": link.access_mode in {"internal", "iam", "oa"}},
            {"key": "fallback", "label": "保留目标系统本地登录和退出能力", "required": True},
            {"key": "l0-l1", "label": "完成 L0/L1 配置与协议检查", "required": True},
            {"key": "l2", "label": "使用真实账号完成生产环境 L2", "required": True},
            {"key": "release", "label": "管理员确认后发布为可免密", "required": True},
        ],
        "security": {
            "ticket_single_use": True,
            "ticket_ttl_seconds": 60,
            "browser_must_not_compute_hmac": True,
            "browser_must_not_store_ticket_as_session": True,
            "secret_location": "server-side environment or secret manager",
            "sensitive_values_included": False,
        },
    }
