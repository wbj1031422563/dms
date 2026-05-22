"""
IAM 集成模块路由配置
"""
from django.urls import path
from .views import (
    SchemaServiceView,
    UserCreateServiceView,
    UserUpdateServiceView,
    UserDeleteServiceView,
    QueryAllUserIdsServiceView,
    QueryUserByIdServiceView,
)
from .auth_views import (
    IAMLoginView,
    IAMLogoutView,
    IAMSSOView,
    IAMTokenLoginView,
    IAMConfigView,
)

app_name = 'iam_integration'

urlpatterns = [
    # ==================== 数据同步接口（供IAM调用） ====================
    path('sync/SchemaService', SchemaServiceView.as_view(), name='schema_service'),
    path('sync/UserCreateService', UserCreateServiceView.as_view(), name='user_create'),
    path('sync/UserUpdateService', UserUpdateServiceView.as_view(), name='user_update'),
    path('sync/UserDeleteService', UserDeleteServiceView.as_view(), name='user_delete'),
    path('sync/QueryAllUserIdsService', QueryAllUserIdsServiceView.as_view(), name='query_all_user_ids'),
    path('sync/QueryUserByIdService', QueryUserByIdServiceView.as_view(), name='query_user_by_id'),
    
    # ==================== 认证接口（前端调用） ====================
    path('auth/login/', IAMLoginView.as_view(), name='iam_login'),
    path('auth/logout/', IAMLogoutView.as_view(), name='iam_logout'),
    path('auth/sso/', IAMSSOView.as_view(), name='iam_sso'),
    path('auth/token-login/', IAMTokenLoginView.as_view(), name='iam_token_login'),
    path('auth/config/', IAMConfigView.as_view(), name='iam_config'),
]
