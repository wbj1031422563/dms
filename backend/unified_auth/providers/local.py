"""本地账号 Provider。

这是统一认证适配层中第一个可独立验收的真实 Provider。它复用现有
``CustomBackend`` 的密码兼容逻辑，但不改变原有 ``/api/login/`` 行为。
"""

from django.contrib.auth import authenticate, get_user_model
from django.db.models import Q

from unified_auth.errors import AUTH_BAD_CREDENTIALS, AUTH_PARAM_MISSING, AUTH_USER_DISABLED

from .base import AuthContext, AuthResult, Identity


class LocalProvider:
    name = "local"
    enabled = True
    capabilities = ("password", "logout")

    def authenticate(self, credentials, context: AuthContext) -> AuthResult:
        identifier = str(credentials.get("username") or credentials.get("identifier") or "").strip()
        password = credentials.get("password")
        if not identifier or not isinstance(password, str) or not password:
            return AuthResult.failure(
                AUTH_PARAM_MISSING,
                provider=self.name,
                correlation_id=context.correlation_id,
            )

        user_model = get_user_model()
        matches = user_model._default_manager.filter(
            Q(username=identifier) | Q(email=identifier) | Q(mobile=identifier)
        ).order_by("pk")
        user = matches.first()
        if user is None:
            return AuthResult.failure(
                AUTH_BAD_CREDENTIALS,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        if not user.is_active:
            return AuthResult.failure(
                AUTH_USER_DISABLED,
                provider=self.name,
                correlation_id=context.correlation_id,
            )

        authenticated = authenticate(
            request=context.request,
            username=user.username,
            password=password,
        )
        if authenticated is None:
            return AuthResult.failure(
                AUTH_BAD_CREDENTIALS,
                provider=self.name,
                correlation_id=context.correlation_id,
            )

        roles = tuple(
            authenticated.role.filter(status=True).values_list("key", flat=True)
        )
        department = getattr(authenticated, "dept", None)
        return AuthResult.success(
            Identity(
                source=self.name,
                subject=str(authenticated.pk),
                username=authenticated.username,
                display_name=authenticated.name or authenticated.username,
                email=authenticated.email or "",
                mobile=authenticated.mobile or "",
                org_code=str(getattr(department, "key", "") or ""),
                roles=roles,
            ),
            provider=self.name,
            correlation_id=context.correlation_id,
        )

    def logout(self, context: AuthContext):
        return {"ok": True, "local_only": True}
