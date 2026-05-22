"""
IAM 认证视图
处理登录、登出、SSO等认证请求
"""
import logging
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from dvadmin.system.models import Users, Role
from .auth_service import iam_auth_service
from .config import get_iam_config

logger = logging.getLogger(__name__)


def get_client_ip(request):
    """获取客户端IP"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
    return ip


def parse_iam_error_message(result):
    """
    解析IAM错误返回中的message字段。
    IAM错误格式: {"message": {"name": "...", "content": "001", "count": "8"}}
    """
    error_info = result.get('message', {})
    if isinstance(error_info, dict):
        error_code = error_info.get('content', '')
        mapped_msg = get_iam_config(f'ERROR_CODES.{error_code}')
        if mapped_msg:
            return mapped_msg
        return error_info.get('name', '认证失败')
    if isinstance(error_info, str) and error_info:
        return error_info
    return '认证失败'


def sync_or_create_iam_user(iam_username, iam_display_name='', iam_email='', iam_mobile=''):
    """
    同步或创建IAM用户，首次创建时分配默认角色。
    :return: (user, created)
    """
    user, created = Users.objects.get_or_create(
        username=iam_username,
        defaults={
            'name': iam_display_name or iam_username,
            'email': iam_email or None,
            'mobile': iam_mobile or None,
            'is_active': True,
            'user_type': 0,
        }
    )

    if created:
        default_role_name = get_iam_config('DEFAULT_ROLE_NAME', '普通用户')
        try:
            default_role = Role.objects.get(name=default_role_name)
            user.role.add(default_role)
            logger.info(f"IAM新用户 {iam_username} 已分配默认角色: {default_role_name}")
        except Role.DoesNotExist:
            logger.error(f"默认角色 '{default_role_name}' 不存在，用户 {iam_username} 没有角色!")
    else:
        user.name = iam_display_name or user.name
        if iam_email:
            user.email = iam_email
        if iam_mobile:
            user.mobile = iam_mobile
        user.save()

    return user, created


@method_decorator(csrf_exempt, name='dispatch')
class IAMLoginView(APIView):
    """
    IAM登录视图
    通过IAM认证中心进行用户认证
    """
    authentication_classes = []
    permission_classes = []
    
    def post(self, request):
        """
        IAM登录
        :param request: 包含 username, password
        :return: JWT token
        """
        username = request.data.get('username', '')
        password = request.data.get('password', '')
        
        if not username or not password:
            return Response({
                'code': 4000,
                'msg': '用户名和密码不能为空',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # 获取客户端IP
        remote_ip = get_client_ip(request)
        
        # 调用IAM认证服务
        success, result = iam_auth_service.full_authenticate(username, password, remote_ip)
        
        if not success:
            error_msg = parse_iam_error_message(result)
            logger.warning(f"IAM登录失败: username={username}, error={error_msg}")
            return Response({
                'code': 4001,
                'msg': error_msg,
                'data': None
            }, status=status.HTTP_401_UNAUTHORIZED)
        
        # 获取IAM用户信息
        token_id = result.get('tokenId')
        attributes = result.get('attributes', {})
        
        iam_username = attributes.get('loginName', username)
        iam_display_name = attributes.get('displayName', '')
        iam_email = attributes.get('mail', '')
        iam_mobile = attributes.get('mobile', '')
        
        try:
            user, created = sync_or_create_iam_user(
                iam_username, iam_display_name, iam_email, iam_mobile
            )
            logger.info(f"IAM登录成功: username={iam_username}, created={created}")
        except Exception as e:
            logger.error(f"同步IAM用户失败: {str(e)}")
            return Response({
                'code': 5000,
                'msg': '同步用户信息失败',
                'data': None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        refresh = RefreshToken.for_user(user)
        
        # 生成 setIDPCookie URL 供前端调用写入SSO Cookie
        set_cookie_url = iam_auth_service.get_set_cookie_url(token_id, remote_ip)
        
        return Response({
            'code': 2000,
            'msg': '登录成功',
            'data': {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'tokenId': token_id,
                'setCookieUrl': set_cookie_url,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'name': user.name,
                    'email': user.email,
                    'mobile': user.mobile,
                }
            }
        })


@method_decorator(csrf_exempt, name='dispatch')
class IAMLogoutView(APIView):
    """
    IAM登出视图
    """
    
    def post(self, request):
        """
        IAM登出
        返回IAM全局登出URL供前端跳转
        """
        # 获取应用登录地址
        app_login_url = request.build_absolute_uri('/api/iam/login/')
        
        # 生成全局登出URL
        logout_url = iam_auth_service.get_logout_url(app_login_url, redirect_to_login=True)
        
        return Response({
            'code': 2000,
            'msg': '登出成功',
            'data': {
                'logoutUrl': logout_url
            }
        })


@method_decorator(csrf_exempt, name='dispatch')
class IAMSSOView(APIView):
    """
    IAM SSO视图
    处理已登录用户的SSO跳转
    """
    authentication_classes = []
    permission_classes = []
    
    def get(self, request):
        """
        检查IAM SSO状态
        如果用户在IAM已登录，返回tokenId用于本地登录
        """
        remote_ip = get_client_ip(request)
        
        success, result = iam_auth_service.get_idp_token(remote_ip)
        
        if success and result.get('data', {}).get('isValid'):
            token_id = result.get('data', {}).get('tokenId')
            return Response({
                'code': 2000,
                'msg': 'SSO有效',
                'data': {
                    'hasSSO': True,
                    'tokenId': token_id
                }
            })
        else:
            return Response({
                'code': 2001,
                'msg': '无有效SSO会话',
                'data': {
                    'hasSSO': False
                }
            })


@method_decorator(csrf_exempt, name='dispatch')
class IAMTokenLoginView(APIView):
    """
    通过IAM Token登录
    用于SSO场景，通过tokenId获取用户信息并登录
    """
    authentication_classes = []
    permission_classes = []
    
    def post(self, request):
        """
        通过tokenId登录
        :param request: 包含 tokenId
        :return: JWT token
        """
        token_id = request.data.get('tokenId', '')
        
        if not token_id:
            return Response({
                'code': 4000,
                'msg': 'tokenId不能为空',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)
        
        remote_ip = get_client_ip(request)
        
        # 验证票据
        valid, _ = iam_auth_service.is_token_valid(token_id, remote_ip)
        if not valid:
            return Response({
                'code': 4001,
                'msg': '票据无效或已过期',
                'data': None
            }, status=status.HTTP_401_UNAUTHORIZED)
        
        # 获取用户信息
        success, user_result = iam_auth_service.get_user_attributes(token_id, remote_ip)
        if not success:
            return Response({
                'code': 4002,
                'msg': '获取用户信息失败',
                'data': None
            }, status=status.HTTP_401_UNAUTHORIZED)
        
        attributes = user_result.get('data', {}).get('attributes', {})
        
        iam_username = attributes.get('loginName', '')
        iam_display_name = attributes.get('displayName', '')
        iam_email = attributes.get('mail', '')
        iam_mobile = attributes.get('mobile', '')
        
        if not iam_username:
            return Response({
                'code': 4003,
                'msg': '无法获取用户名',
                'data': None
            }, status=status.HTTP_401_UNAUTHORIZED)
        
        try:
            user, created = sync_or_create_iam_user(
                iam_username, iam_display_name, iam_email, iam_mobile
            )
            logger.info(f"IAM Token登录成功: username={iam_username}, created={created}")
        except Exception as e:
            logger.error(f"同步IAM用户失败: {str(e)}")
            return Response({
                'code': 5000,
                'msg': '同步用户信息失败',
                'data': None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        refresh = RefreshToken.for_user(user)
        
        # 生成 setIDPCookie URL 供前端调用写入SSO Cookie
        set_cookie_url = iam_auth_service.get_set_cookie_url(token_id, remote_ip)
        
        return Response({
            'code': 2000,
            'msg': '登录成功',
            'data': {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'tokenId': token_id,
                'setCookieUrl': set_cookie_url,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'name': user.name,
                    'email': user.email,
                    'mobile': user.mobile,
                }
            }
        })


@method_decorator(csrf_exempt, name='dispatch')
class IAMConfigView(APIView):
    """
    IAM配置信息视图
    返回前端需要的IAM配置
    """
    authentication_classes = []
    permission_classes = []
    
    def get(self, request):
        """获取IAM配置"""
        return Response({
            'code': 2000,
            'msg': 'success',
            'data': {
                'iamHost': get_iam_config('IAM_HOST'),
                'appId': get_iam_config('APP_ID'),
                'enableIAM': True,
            }
        })
