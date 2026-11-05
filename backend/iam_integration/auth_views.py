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
from rest_framework.renderers import JSONRenderer
from rest_framework import status

from dvadmin.system.auth_audit import AUTH_ERROR_CODES, record_auth_audit
from dvadmin.system.models import Users, Role, LoginLog
from dvadmin.utils.request_util import get_request_ip, get_ip_analysis, get_browser, get_os
from .auth_service import iam_auth_service
from .config import get_iam_config
from .views import _password_has_risky_chars

logger = logging.getLogger(__name__)


def _save_iam_login_log(request, user):
    """保存 IAM 登录日志（login_type=3），与本地登录日志同表。"""
    try:
        from user_agents import parse
        ip = get_request_ip(request=request)
        analysis_data = get_ip_analysis(ip)
        analysis_data['username'] = user.username
        analysis_data['ip'] = ip
        analysis_data['agent'] = str(parse(request.META.get('HTTP_USER_AGENT', '')))
        analysis_data['browser'] = get_browser(request)
        analysis_data['os'] = get_os(request)
        analysis_data['creator_id'] = user.id
        analysis_data['dept_belong_id'] = str(getattr(user, 'dept_id', '') or '')
        analysis_data['login_type'] = 3  # IAM登录
        LoginLog.objects.create(**analysis_data)
    except Exception as e:
        logger.warning(f"IAM登录日志保存失败: {e}")

# 尝试导入角色集成模块（如果未安装则回退到基础版本）
try:
    from iam_role_integration.integration import sync_or_create_iam_user_with_roles

    _HAS_ROLE_INTEGRATION = True
except ImportError:
    _HAS_ROLE_INTEGRATION = False
    logger.warning("iam_role_integration 未安装，IAM 登录将不自动同步角色")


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


def sync_or_create_iam_user(iam_username, iam_display_name='', iam_email='', iam_mobile='',
                          iam_roles=None, iam_token_id='', remote_ip='', form_username=''):
    """
    同步或创建 IAM 用户，首次创建时分配默认角色。

    如果 iam_role_integration 已安装，则同时同步 IAM 角色；
    否则回退为基础版本（仅分配默认角色）。

    :param iam_username:   IAM 返回的 loginName（可能是工号）
    :param iam_display_name: 显示名称
    :param iam_email:      邮箱
    :param iam_mobile:     手机号
    :param iam_roles:      IAM 角色列表（来自 spRoleList）
    :param iam_token_id:   IAM 认证票据
    :param remote_ip:      客户端 IP
    :param form_username:  用户登录表单输入的用户名（用于兜底匹配）
    :return: (user, created)
    """
    if _HAS_ROLE_INTEGRATION:
        user, created, _summary = sync_or_create_iam_user_with_roles(
            iam_username=iam_username,
            iam_display_name=iam_display_name,
            iam_email=iam_email,
            iam_mobile=iam_mobile,
            iam_roles=iam_roles,
            iam_token_id=iam_token_id,
            remote_ip=remote_ip,
            form_username=form_username,
        )
        return user, created

    # 回退：基础版本（无角色同步）
    # 多字段匹配：IAM 可能返回工号而非用户名，先按 username 查，再按 first_name(工号) 查
    user = Users.objects.filter(username=iam_username).first()
    if not user and form_username and form_username != iam_username:
        user = Users.objects.filter(username=form_username).first()
    if not user:
        user = Users.objects.filter(first_name=iam_username).first()
    if not user and form_username:
        user = Users.objects.filter(first_name=form_username).first()

    created = False
    if user:
        # 已有用户：更新信息
        user.name = iam_display_name or user.name
        if iam_email:
            user.email = iam_email
        if iam_mobile:
            user.mobile = iam_mobile
        user.save()
    else:
        # 新建用户
        created = True
        user = Users.objects.create(
            username=iam_username,
            name=iam_display_name or iam_username,
            email=iam_email or None,
            mobile=iam_mobile or None,
            is_active=True,
            user_type=0,
        )

    if created:
        # 优先按 key="public" 查找，找不到再按 name 兜底
        default_role = Role.objects.filter(key="public").first()
        if not default_role:
            default_role_name = get_iam_config('DEFAULT_ROLE_NAME', '用户')
            default_role = Role.objects.filter(name=default_role_name).first()
        if default_role:
            user.role.add(default_role)
            logger.info(f"IAM新用户 {iam_username} 已分配默认角色: {default_role.name}")
        else:
            logger.error(f"默认角色不存在，用户 {iam_username} 没有角色!")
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
    renderer_classes = [JSONRenderer]

    def get(self, request):
        """GET 请求返回 405，避免触发 Browsable API 模板渲染"""
        return Response({'code': 4050, 'msg': '请使用 POST 登录'}, status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def post(self, request):
        """
        IAM登录
        :param request: 包含 username, password
        :return: JWT token
        """
        username = request.data.get('username', '')
        password = request.data.get('password', '')
        
        if not username or not password:
            record_auth_audit(request, provider="iam", action="login", result="failure",
                              error_code=AUTH_ERROR_CODES["credentials_missing"], username=username,
                              target_system="dms")
            return Response({
                'code': 4000,
                'error_code': AUTH_ERROR_CODES['credentials_missing'],
                'msg': '用户名和密码不能为空',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)

        # 工号（6开头纯数字）禁止IAM登录，请用OA拼音账号
        if username.isdigit() and username.startswith('6'):
            record_auth_audit(request, provider="iam", action="login", result="failure",
                              error_code=AUTH_ERROR_CODES["iam_rejected"], username=username,
                              target_system="dms")
            return Response({
                'code': 4001,
                'error_code': AUTH_ERROR_CODES['iam_rejected'],
                'msg': '请以OA账号登录',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)

        # 获取客户端IP
        remote_ip = get_client_ip(request)
        
        # 调用IAM认证服务
        success, result = iam_auth_service.full_authenticate(username, password, remote_ip)

        if not success:
            error_msg = parse_iam_error_message(result)
            # 特殊字符密码增强提示（与 views.py restful-login / IDPAuthenticate 一致）：
            # IAM 认证接口对 <> 等特殊字符解码有缺陷，官网可登录但 REST 认证失败
            if _password_has_risky_chars(password):
                error_msg += (
                    "；您的密码含特殊字符，统一身份认证接口可能不支持"
                    "（官网可正常登录），建议到统一身份认证官网修改密码后重试"
                )
            logger.warning(f"IAM登录失败: username={username}, error={error_msg}")
            record_auth_audit(request, provider="iam", action="login", result="failure",
                              error_code=AUTH_ERROR_CODES["iam_rejected"], username=username,
                              target_system="dms", detail={"reason": "iam_auth_failed"})
            return Response({
                'code': 4001,
                'error_code': AUTH_ERROR_CODES['iam_rejected'],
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
        # IAM 返回的角色列表（可能是 list[str] 或 list[dict]）
        sp_role_list = attributes.get('spRoleList') or []

        try:
            user, created = sync_or_create_iam_user(
                iam_username=iam_username,
                iam_display_name=iam_display_name,
                iam_email=iam_email,
                iam_mobile=iam_mobile,
                iam_roles=sp_role_list if sp_role_list else None,
                iam_token_id=token_id or '',
                remote_ip=remote_ip,
                form_username=username,  # 登录表单输入的用户名，用于兜底匹配 BIM 推送的拼音账号
            )
            logger.info(f"IAM登录成功: username={iam_username}, created={created}")
        except Exception as e:
            logger.error(f"同步IAM用户失败: {str(e)}")
            record_auth_audit(request, provider="iam", action="login", result="failure",
                              error_code=AUTH_ERROR_CODES["user_sync_failed"], username=iam_username,
                              target_system="dms", detail={"reason": "user_sync_failed"})
            return Response({
                'code': 5000,
                'error_code': AUTH_ERROR_CODES['user_sync_failed'],
                'msg': '同步用户信息失败',
                'data': None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 记录 IAM 登录日志（login_type=3）
        request.user = user
        _save_iam_login_log(request, user)
        record_auth_audit(request, provider="iam", action="login", result="success",
                          username=user.username, target_system="dms", subject_user=user,
                          detail={"created": created, "login_type": 3})

        refresh = RefreshToken.for_user(user)

        # 生成 setIDPCookie URL 供前端调用写入SSO Cookie
        set_cookie_url = iam_auth_service.get_set_cookie_url(token_id, remote_ip)

        # 组织信息
        user_dept = getattr(user, "dept", None)
        dept_info = {"dept_id": user_dept.id, "dept_name": user_dept.name} if user_dept else {}
        role_info = list(getattr(user, "role", None).values("id", "name", "key")) if getattr(user, "role", None) else []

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
                    'dept_info': dept_info,
                    'role_info': role_info,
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

        try:
            success, result = iam_auth_service.get_idp_token(remote_ip)

            if success and isinstance(result, dict) and result.get('data', {}).get('isValid'):
                token_id = result.get('data', {}).get('tokenId')
                return Response({
                    'code': 2000,
                    'msg': 'SSO有效',
                    'data': {
                        'hasSSO': True,
                        'tokenId': token_id
                    }
                })
        except Exception:
            pass

        return Response({
            'code': 2000,
            'msg': 'ok',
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
        # IAM 返回的角色列表
        sp_role_list = attributes.get('spRoleList') or []

        if not iam_username:
            return Response({
                'code': 4003,
                'msg': '无法获取用户名',
                'data': None
            }, status=status.HTTP_401_UNAUTHORIZED)

        try:
            user, created = sync_or_create_iam_user(
                iam_username=iam_username,
                iam_display_name=iam_display_name,
                iam_email=iam_email,
                iam_mobile=iam_mobile,
                iam_roles=sp_role_list if sp_role_list else None,
                iam_token_id=token_id or '',
                remote_ip=remote_ip,
                form_username=iam_username,  # Token登录无表单输入，用 IAM 返回的用户名兜底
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
