"""
IAM 统一身份认证集成配置
"""

# IAM配置
IAM_CONFIG = {
    # ==================== 认证相关配置 ====================
    # IAM认证中心地址
    'IAM_HOST': 'https://iamtest.weichai.com',
    # 应用标识（需要向IAM申请）
    'APP_ID': 'dvadmin_app',
    # 应用ID（需要向IAM申请）
    'ENTITY_ID': 'dvadmin_app',
    
    # ==================== 数据同步相关配置 ====================
    # BIM调用授权账号（由DVAdmin提供给IAM）
    'BIM_REMOTE_USER': 'bim_dvadmin',
    # BIM调用授权密码
    'BIM_REMOTE_PWD': 'DvAdmin@2024#Secure',
    # SM4加密密钥（16位）
    'SM4_KEY': 'JLB6L6MJVIT5Z7IL',
    
    # ==================== 密码加密配置 ====================
    # 密码SM4加密密钥（测试环境）
    'PASSWORD_SM4_KEY_TEST': 'Q8E%YTU2)gZrc~AG',
    # 密码SM4加密密钥（生产环境）
    'PASSWORD_SM4_KEY_PROD': 'cKR)4UX~vSUN%P3v',
    
    # ==================== 环境配置 ====================
    # 是否为测试环境
    'IS_TEST_ENV': True,
    
    # ==================== 认证接口路径 ====================
    'AUTH_PATHS': {
        'authenticate': '/idp/restful/IDPAuthenticate',
        'is_token_valid': '/idp/restful/isIDPTokenValid',
        'get_user_attributes': '/idp/restful/getIDPUserAttributes',
        'set_idp_cookie': '/idp/restful/setIDPCookie',
        'get_idp_token': '/idp/restful/getIDPToken',
        'global_logout': '/idp/profile/OAUTH2/Redirect/GLO',
        'send_sms_code': '/idp/restful/sendSMCheckCode',
    },
    
    # ==================== 数据同步接口路径 ====================
    'SYNC_PATHS': {
        'schema_service': '/iam/sync/SchemaService',
        'user_create': '/iam/sync/UserCreateService',
        'user_update': '/iam/sync/UserUpdateService',
        'user_delete': '/iam/sync/UserDeleteService',
        'query_all_user_ids': '/iam/sync/QueryAllUserIdsService',
        'query_user_by_id': '/iam/sync/QueryUserByIdService',
    },
    
    # ==================== 错误码映射 ====================
    'ERROR_CODES': {
        '001': '用户名或密码错误',
        '002': '用户密码已过期',
        '003': '用户被禁用',
        '004': '用户被锁定',
        '005': '管理员强制修改密码',
        '009': '认证方式配置异常',
        'Parameters_missing': '参数缺失',
        'invalid_appId': '应用标识无效',
        'invalid_auth_method': '认证方式无效',
        'wrong_remoteIp': 'IP地址验证失败',
    },
    
    # ==================== 同步配置 ====================
    # IAM同步用户默认角色
    'DEFAULT_ROLE_NAME': '普通用户',
    # 是否允许本地账号管理（IAM集成后建议关闭）
    'ALLOW_LOCAL_USER_MANAGEMENT': False,
}


def get_iam_config(key=None, default=None):
    """
    获取IAM配置
    :param key: 配置键名，支持点号分隔的嵌套获取
    :param default: 默认值
    :return: 配置值
    """
    if key is None:
        return IAM_CONFIG
    
    keys = key.split('.')
    value = IAM_CONFIG
    
    for k in keys:
        if isinstance(value, dict) and k in value:
            value = value[k]
        else:
            return default
    
    return value


def get_password_sm4_key():
    """获取当前环境的密码加密密钥"""
    if get_iam_config('IS_TEST_ENV', True):
        return get_iam_config('PASSWORD_SM4_KEY_TEST')
    return get_iam_config('PASSWORD_SM4_KEY_PROD')


def get_auth_url(path_name):
    """获取认证接口完整URL"""
    host = get_iam_config('IAM_HOST')
    path = get_iam_config(f'AUTH_PATHS.{path_name}', '')
    return f"{host}{path}"
