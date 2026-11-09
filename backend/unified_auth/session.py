"""统一认证结果到 DMS 本地会话的安全边界。

该模块只负责把已经完成 Provider 认证的最小 Identity 映射到 DMS 本地用户，
再签发现有 SimpleJWT 格式的会话。统一会话开关默认关闭，避免新入口绕过
现网登录流程；OA ticket 仍由 OA 专用入站链路处理。
"""

from collections.abc import Iterable

from django.conf import settings
from django.db.models import Q
from rest_framework_simplejwt.tokens import RefreshToken

from dvadmin.system.models import Users

from .errors import AUTH_IDENTITY_MISSING, AUTH_USER_DISABLED, AUTH_USER_NOT_FOUND
from .providers.base import Identity


SESSION_PROVIDER_ALLOWLIST = frozenset(("local", "iam"))


def session_enabled() -> bool:
    """读取显式开关；未配置时保持关闭。"""

    return bool(getattr(settings, "UNIFIED_AUTH_SESSION_ENABLED", False))


def _candidate_users(values: Iterable[str]):
    """按多个稳定身份字段匹配用户，并保留冲突信息供调用方拒绝。"""

    user_ids: set[int] = set()
    users_by_id = {}
    for value in values:
        value = str(value or "").strip()
        if not value:
            continue
        matches = Users.objects.filter(
            Q(username=value)
            | Q(email=value)
            | Q(mobile=value)
            | Q(first_name=value)
            | Q(last_name=value)
        ).filter(is_active=True)
        for user in matches:
            user_ids.add(user.pk)
            users_by_id[user.pk] = user
    return [users_by_id[user_id] for user_id in sorted(user_ids)]


def resolve_local_user(identity: Identity, provider: str) -> tuple[Users | None, str]:
    """将统一身份映射到唯一的 DMS 用户，不执行自动建号。"""

    if identity is None or not str(identity.subject or "").strip():
        return None, AUTH_IDENTITY_MISSING

    if provider == "local":
        try:
            user = Users.objects.filter(pk=int(identity.subject), is_active=True).first()
        except (TypeError, ValueError):
            user = None
        return (user, "") if user is not None else (None, AUTH_USER_NOT_FOUND)

    if provider != "iam":
        return None, AUTH_USER_NOT_FOUND

    candidates = _candidate_users(
        (identity.username, identity.subject, identity.email, identity.mobile)
    )
    if len(candidates) != 1:
        return None, AUTH_USER_NOT_FOUND
    return candidates[0], ""


def build_session_payload(user: Users) -> dict:
    """签发与现网登录兼容的 DMS JWT 会话载荷。"""

    refresh = RefreshToken.for_user(user)
    payload = {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "session_type": "dms-jwt",
        "pwd_change_count": user.pwd_change_count,
        "user": {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "avatar": user.avatar,
            "user_type": user.user_type,
        },
    }
    department = getattr(user, "dept", None)
    if department:
        payload["user"]["dept_info"] = {
            "dept_id": department.id,
            "dept_name": department.name,
        }
    role = getattr(user, "role", None)
    if role:
        payload["user"]["role_info"] = list(role.values("id", "name", "key"))
    return payload


def validate_session_user(user: Users | None) -> str:
    """确认用户仍可建立本地会话。"""

    if user is None:
        return AUTH_USER_NOT_FOUND
    if not user.is_active:
        return AUTH_USER_DISABLED
    return ""
