"""
IAM 角色集成中间件
1. 登录后的角色同步（与 IAMLoginView 配合）
2. Token 刷新时的角色检查
3. 角色缓存预热
"""
import logging
from django.utils.deprecation import MiddlewareMixin
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from iam_role_integration.config import get_role_config
from iam_role_integration.cache import role_cache_manager

logger = logging.getLogger(__name__)


class IAMRoleRefreshMiddleware(MiddlewareMixin):
    """
    IAM 角色刷新中间件
    在每次请求时检查用户角色缓存状态，必要时触发后台刷新

    注意：实际的角色刷新通过 JWT Token Refresh 流程触发，
    此中间件仅做轻量级的缓存检查和统计。
    """

    def process_request(self, request):
        # 仅处理需要认证的 API 请求
        if not request.path.startswith('/api/'):
            return None

        # 排除认证相关端点
        skip_paths = [
            '/api/login/', '/api/iam/', '/api/token/',
            '/api/swagger/', '/api/redoc/',
        ]
        if any(request.path.startswith(p) for p in skip_paths):
            return None

        # 标记请求（不做重操作，仅做标记）
        request._iam_role_checked = False

        return None

    def process_response(self, request, response):
        # 如果响应是 401 且与角色有关，可在此处理
        return response


class RoleCacheWarmupMiddleware(MiddlewareMixin):
    """
    角色缓存预热中间件
    在用户认证后，如果缓存未命中，标记需要预热的用户
    实际预热由 SyncEngine 在登录/Refresh 时完成
    """

    def process_request(self, request):
        if not hasattr(request, 'user') or not request.user.is_authenticated:
            return None

        user = request.user
        if user.is_anonymous:
            return None

        # 检查缓存是否存在
        cached = role_cache_manager.get_user_roles(user.id)

        if cached is None:
            # 缓存未命中，标记以便后续处理
            request._iam_role_cache_miss = True
            logger.debug(
                f"角色缓存未命中: user={user.username}, "
                f"将在下次 Refresh Token 时预热"
            )

        return None
