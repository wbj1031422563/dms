"""集成中心的数据摘要适配器契约。

首版只定义跨系统接入边界，不直接调用目标系统，也不伪造“数据适配已完成”。
真实适配器实现应在服务端注册，并独立经过认证、数据权限、超时和降级验收。
"""

from .models import SsoAppLink
from integration_core.registry import adapter_registry


DATA_ADAPTER_CONTRACT_VERSION = "sso-data-adapter-v1"


def build_data_adapter_contract(link: SsoAppLink) -> dict:
    """返回给新系统开发人员的低敏只读摘要适配器契约。"""

    return {
        "contract_version": DATA_ADAPTER_CONTRACT_VERSION,
        "status": "planned",
        "enabled": False,
        "kind": "read-only-summary",
        "runtime": {
            "registry": "integration_core.adapter_registry",
            "registered_adapters": adapter_registry.describe(),
            "activation_requires_server_side_implementation": True,
        },
        "source": {
            "system_id": link.id,
            "system_code": link.system_code,
            "description": "按应用登记册关联来源系统；不允许前端自行拼接目标地址",
        },
        "request": {
            "direction": "dms-server-to-target-server",
            "transport": "server-side-adapter",
            "timeout_seconds": 5,
            "retry": {
                "max_attempts": 1,
                "reason": "避免门户请求放大目标系统故障",
            },
            "subject_context": "当前用户的最小身份与访问范围由服务端生成",
        },
        "response": {
            "content_type": "application/json",
            "schema": {
                "items": "array",
                "total": "integer",
                "generated_at": "ISO-8601 datetime",
            },
            "maximum_items": 20,
            "no_html_or_raw_upstream_body": True,
        },
        "security": {
            "server_side_only": True,
            "scope_checked_before_request": True,
            "business_permission_checked_by_source": True,
            "browser_direct_request_forbidden": True,
            "sensitive_values_included": False,
        },
        "degradation": {
            "timeout": "show-unavailable",
            "upstream_5xx": "show-unavailable",
            "permission_denied": "show-no-access",
            "invalid_payload": "show-unavailable",
            "cache_policy": "按用户和访问范围隔离，首版默认不缓存敏感业务数据",
        },
        "acceptance": [
            "认证链路与数据链路分别验收",
            "服务端验证用户身份和业务访问范围",
            "目标系统异常时门户其他卡片仍可用",
            "不把原始响应、token 或密钥返回浏览器",
        ],
    }
