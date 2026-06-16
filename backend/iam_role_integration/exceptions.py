"""
IAM 角色集成自定义异常
"""


class IAMRoleIntegrationError(Exception):
    """IAM 角色集成基础异常"""
    pass


class IAMConnectionError(IAMRoleIntegrationError):
    """IAM 服务连接失败"""
    pass


class IAMAuthenticationError(IAMRoleIntegrationError):
    """IAM 认证失败"""
    pass


class IAMRoleNotFoundError(IAMRoleIntegrationError):
    """IAM 角色不存在于本地映射表中"""
    pass


class RoleSyncError(IAMRoleIntegrationError):
    """角色同步失败"""
    pass


class RoleMappingError(IAMRoleIntegrationError):
    """角色映射错误"""
    pass


class CacheBackendError(IAMRoleIntegrationError):
    """缓存后端错误"""
    pass


class DeactivatedMappingError(IAMRoleIntegrationError):
    """映射已被停用"""
    pass
