"""
IAM 角色集成配置
扩展原有 iam_integration 配置，增加角色同步相关参数
"""
from django.conf import settings
from iam_integration.config import get_iam_config


# ==================== 角色同步配置 ====================
IAM_ROLE_CONFIG = {
    # ---------- 角色获取接口 ----------
    # IAM 获取用户角色的接口路径
    'ROLE_PATHS': {
        'get_user_roles': '/idp/restful/getUserRoles',
        'get_all_roles': '/idp/restful/getAllRoles',
        'get_role_detail': '/idp/restful/getRoleDetail',
    },

    # ---------- 同步策略 ----------
    # 角色同步模式:
    #   'iam_authoritative' — IAM 权威，登录时以 IAM 角色覆盖本地角色
    #   'merge'            — 合并模式，取 IAM 角色和本地手动分配角色的并集
    #   'local_fallback'   — IAM 优先，IAM 故障时使用本地角色
    'SYNC_MODE': 'merge',

    # 登录时是否自动同步角色
    'AUTO_SYNC_ON_LOGIN': True,

    # Token Refresh 时是否重新获取角色
    'REFRESH_ROLES_ON_TOKEN_REFRESH': True,

    # ---------- 缓存配置 ----------
    # 角色缓存过期时间（秒），默认 30 分钟
    'ROLE_CACHE_TTL': 1800,
    # 缓存 Key 前缀
    'ROLE_CACHE_PREFIX': 'iam:role:user:',
    # 是否启用 Redis 缓存（False 则使用数据库查询）
    'USE_REDIS_CACHE': getattr(settings, 'REDIS_ENABLE', False),

    # ---------- 重试与超时 ----------
    # IAM 接口调用超时（秒）
    'IAM_REQUEST_TIMEOUT': 15,
    # 失败重试次数
    'MAX_RETRIES': 2,
    # 重试间隔（秒）
    'RETRY_DELAY': 0.5,

    # ---------- 多角色支持 ----------
    # 是否允许用户同时拥有多个角色
    'ALLOW_MULTI_ROLES': True,
    # 多角色用户登录后的默认行为:
    #   'union'  — 取所有角色权限的并集
    #   'first'  — 使用第一个角色
    #   'select' — 要求用户选择一个活跃角色
    'MULTI_ROLE_DEFAULT_STRATEGY': 'union',
    # 是否允许前端切换当前活跃角色
    'ALLOW_ROLE_SWITCHING': True,

    # ---------- 部门同步 ----------
    # 是否同步 IAM 组织架构到本地 Dept
    'SYNC_IAM_DEPT': False,
    # IAM 用户属性中表示部门的字段名
    'IAM_DEPT_ATTRIBUTE': 'department',
    # IAM 用户属性中表示部门编码的字段名
    'IAM_DEPT_CODE_ATTRIBUTE': 'departmentCode',

    # ---------- 默认值 ----------
    # 当 IAM 未返回角色时分配的默认本地角色名称
    'DEFAULT_ROLE_NAME': '普通用户',
    # 新用户自动分配默认角色的开关
    'AUTO_ASSIGN_DEFAULT_ROLE': True,

    # ---------- 日志 ----------
    # 是否记录详细同步日志
    'VERBOSE_SYNC_LOGGING': True,
    # 是否将同步记录写入数据库
    'DB_SYNC_LOGGING': True,
}

# ==================== IAM 角色接口 URL 获取 ====================


def get_role_url(path_name: str) -> str:
    """
    获取角色相关接口的完整 URL
    :param path_name: 路径配置键名（如 'get_user_roles'）
    :return: 完整 URL
    """
    host = get_iam_config('IAM_HOST')
    path = IAM_ROLE_CONFIG['ROLE_PATHS'].get(path_name, '')
    return f"{host}{path}"


def get_role_config(key=None, default=None):
    """
    获取角色集成配置
    :param key: 配置键名，支持点号分隔的嵌套获取
    :param default: 默认值
    :return: 配置值
    """
    if key is None:
        return IAM_ROLE_CONFIG

    keys = key.split('.')
    value = IAM_ROLE_CONFIG

    for k in keys:
        if isinstance(value, dict) and k in value:
            value = value[k]
        else:
            return default

    return value
