"""可复制到其它语言/系统的内部 SSO v1 契约说明。"""

from .protocol import AUTHORIZE_PATH, STATE_PATTERN, build_introspect_payload


CONTRACT_VERSION = "internal-sso-v1"
ISSUE_ENDPOINT = "POST /api/internal-sso/issue-ticket/"
AUTHORIZE_ENDPOINT = "POST /api/internal-sso/authorize/"
INTROSPECT_ENDPOINT = "POST /api/internal-sso/introspect/"
TICKET_TTL_SECONDS = 60
TIMESTAMP_SKEW_SECONDS = 300
IDENTITY_FIELDS = (
    "user_id",
    "username",
    "name",
    "work_no",
    "email",
    "mobile",
    "dept_id",
    "dept_name",
)

# 仅用于新系统在 Java/Node/Go 等语言中做协议自测，绝不能作为环境密钥。
FIXTURE = {
    "ticket": "ticket-fixture-001",
    "target": "sys_x",
    "ts": 1700000000,
    "secret": "test-only-contract-secret",
}


def build_contract_document() -> dict:
    """返回不读取服务器配置的 machine-readable v1 契约文档。"""

    payload = build_introspect_payload(
        FIXTURE["ticket"], FIXTURE["target"], FIXTURE["ts"], FIXTURE["secret"]
    )
    return {
        "contract_version": CONTRACT_VERSION,
        "endpoints": {
            "issue_ticket": ISSUE_ENDPOINT,
            "introspect": INTROSPECT_ENDPOINT,
        },
        "standalone_entry": {
            "browser_path": f"/#{AUTHORIZE_PATH}",
            "authorize_endpoint": AUTHORIZE_ENDPOINT,
            "fields": ["target", "state"],
            "state_pattern": STATE_PATTERN.pattern,
            "requires_target_opt_in_and_own_secret": True,
            "state_required_at_introspect": True,
        },
        "signature": {
            "algorithm": "HMAC-SHA256",
            "message": "target|ticket|ts",
            "encoding": "UTF-8",
            "output": "lowercase hex",
        },
        "lifetime": {
            "ticket_ttl_seconds": TICKET_TTL_SECONDS,
            "timestamp_skew_seconds": TIMESTAMP_SKEW_SECONDS,
            "single_use": True,
        },
        "introspect_request_fields": ["ticket", "target", "ts", "sig"],
        "identity_fields": list(IDENTITY_FIELDS),
        "fixture": {
            "ticket": FIXTURE["ticket"],
            "target": FIXTURE["target"],
            "ts": FIXTURE["ts"],
            "secret": FIXTURE["secret"],
            "expected_payload": payload,
        },
        "security": {
            "secret_location": "server-side secret manager or environment",
            "browser_must_not_compute_hmac": True,
            "browser_must_not_store_ticket_as_session": True,
            "target_is_server_bound": True,
        },
    }
