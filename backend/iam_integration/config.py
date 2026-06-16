"""
IAM 统一身份认证集成配置

所有配置均支持环境变量覆盖（优先级：环境变量 > 默认值）。
生产环境通过设置环境变量切换，无需修改代码。
"""

import os as _os


def _env_bool(name: str, default: bool = True) -> bool:
    val = _os.environ.get(name, str(default)).strip().lower()
    return val in {"1", "true", "yes", "on"}


def _env(name: str, default: str = "") -> str:
    return _os.environ.get(name, default)


# ================================================================
# 认证中心
# ================================================================
IAM_HOST = _env("IAM_HOST", "https://iamtest.weichai.com")
IAM_APP_ID = _env("IAM_APP_ID", "dvadmin_app")
IAM_ENTITY_ID = _env("IAM_ENTITY_ID", IAM_APP_ID)

# ================================================================
# BIM 数据同步 — 授权凭据（DMS 提供给 IAM）
# ================================================================
BIM_REMOTE_USER = _env("IAM_SYNC_REMOTE_USER", "dms_bim_sync")
BIM_REMOTE_PWD = _env("IAM_SYNC_REMOTE_PWD", "Dms#Bim@Sync!2026#Kx9")

# SM4 加密密钥（16位，须与 IAM 协商一致）
SM4_KEY = _env("IAM_SYNC_SM4_KEY", "K7M2XQ9FVT3BGL6R")

# 是否验证 BIM 请求签名
BIM_SIGNATURE_VERIFY = _env_bool("IAM_SYNC_SIGNATURE_VERIFY", False)

# ================================================================
# Restful 登录 — 密码加密
# ================================================================
IS_TEST_ENV = _env_bool("IAM_IS_TEST_ENV", True)

PASSWORD_SM4_KEY_TEST = _env("IAM_PASSWORD_SM4_KEY_TEST", "Q8E%YTU2)gZrc~AG")
PASSWORD_SM4_KEY_PROD = _env("IAM_PASSWORD_SM4_KEY_PROD", "cKR)4UX~vSUN%P3v")


def get_password_sm4_key():
    """获取当前环境的密码 SM4 加密密钥"""
    return PASSWORD_SM4_KEY_TEST if IS_TEST_ENV else PASSWORD_SM4_KEY_PROD


# ================================================================
# 接口路径
# ================================================================
AUTH_PATHS = {
    "authenticate": "/idp/restful/IDPAuthenticate",
    "is_token_valid": "/idp/restful/isIDPTokenValid",
    "get_user_attributes": "/idp/restful/getIDPUserAttributes",
    "set_idp_cookie": "/idp/restful/setIDPCookie",
    "get_idp_token": "/idp/restful/getIDPToken",
    "global_logout": "/idp/profile/OAUTH2/Redirect/GLO",
    "send_sms_code": "/idp/restful/sendSMCheckCode",
}

SYNC_PATHS = {
    "schema_service": "/iam/sync/SchemaService",
    "user_create": "/iam/sync/UserCreateService",
    "user_update": "/iam/sync/UserUpdateService",
    "user_delete": "/iam/sync/UserDeleteService",
    "query_all_user_ids": "/iam/sync/QueryAllUserIdsService",
    "query_user_by_id": "/iam/sync/QueryUserByIdService",
}

# ================================================================
# 错误码映射
# ================================================================
ERROR_CODES = {
    "001": "用户名或密码错误",
    "002": "用户密码已过期",
    "003": "用户被禁用",
    "004": "用户被锁定",
    "005": "管理员强制修改密码",
    "009": "认证方式配置异常",
    "Parameters_missing": "参数缺失",
    "invalid_appId": "应用标识无效",
    "invalid_auth_method": "认证方式无效",
    "wrong_remoteIp": "IP地址验证失败",
}

# ================================================================
# 同步策略
# ================================================================
DEFAULT_ROLE_NAME = _env("IAM_DEFAULT_USER_ROLE_KEY", "普通用户")
ALLOW_LOCAL_USER_MANAGEMENT = _env_bool("IAM_ALLOW_LOCAL_USER_MANAGEMENT", False)

# ================================================================
# 兼容旧 API 的字典形式（保持现有调用 get_iam_config() 不报错）
# ================================================================
IAM_CONFIG = {
    "IAM_HOST": IAM_HOST,
    "APP_ID": IAM_APP_ID,
    "ENTITY_ID": IAM_ENTITY_ID,
    "BIM_REMOTE_USER": BIM_REMOTE_USER,
    "BIM_REMOTE_PWD": BIM_REMOTE_PWD,
    "SM4_KEY": SM4_KEY,
    "PASSWORD_SM4_KEY_TEST": PASSWORD_SM4_KEY_TEST,
    "PASSWORD_SM4_KEY_PROD": PASSWORD_SM4_KEY_PROD,
    "IS_TEST_ENV": IS_TEST_ENV,
    "AUTH_PATHS": AUTH_PATHS,
    "SYNC_PATHS": SYNC_PATHS,
    "ERROR_CODES": ERROR_CODES,
    "DEFAULT_ROLE_NAME": DEFAULT_ROLE_NAME,
    "ALLOW_LOCAL_USER_MANAGEMENT": ALLOW_LOCAL_USER_MANAGEMENT,
}


def get_iam_config(key=None, default=None):
    """
    获取 IAM 配置（兼容旧 API）
    :param key: 配置键名，支持点号分隔的嵌套获取
    :param default: 默认值
    """
    if key is None:
        return IAM_CONFIG

    keys = key.split(".")
    value = IAM_CONFIG

    for k in keys:
        if isinstance(value, dict) and k in value:
            value = value[k]
        else:
            return default

    return value


def get_auth_url(path_name):
    """获取认证接口完整 URL"""
    path = AUTH_PATHS.get(path_name, "")
    return f"{IAM_HOST}{path}"
