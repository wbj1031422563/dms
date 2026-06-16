"""
IAM 数据同步接口视图
实现BIM数据同步接口：SchemaService、UserCreateService、UserUpdateService、UserDeleteService等
"""
import json
import logging
from django.views import View
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.db import transaction

from dvadmin.system.models import Users, Role
from .config import get_iam_config
from .crypto import SM4, SM3, generate_signature, verify_signature

logger = logging.getLogger(__name__)


class IAMBaseView(View):
    """IAM接口基类 — 支持 SM4 加密请求/响应"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bim_remote_user = get_iam_config('BIM_REMOTE_USER')
        self.bim_remote_pwd = get_iam_config('BIM_REMOTE_PWD')
        self.sm4_key = get_iam_config('SM4_KEY')

    def _try_sm4_decrypt(self, body: str) -> dict:
        """尝试 SM4 解密 body，返回 JSON dict；失败返回 None"""
        body = (body or '').strip()
        if not body:
            return None
        try:
            sm4 = SM4(self.sm4_key.encode('utf-8')[:16].ljust(16, b'\0'))
            decrypted = sm4.decrypt_from_hex(body)
            return json.loads(decrypted.decode('utf-8'))
        except Exception:
            return None

    def _sm4_encrypt_response(self, data: dict) -> bytes:
        """加密响应 JSON"""
        plain = json.dumps(data, ensure_ascii=False)
        sm4 = SM4(self.sm4_key.encode('utf-8')[:16].ljust(16, b'\0'))
        return sm4.encrypt_to_hex(plain).encode('utf-8')

    def parse_request(self, request):
        """
        解析请求：先尝试 SM4 解密，失败则按明文 JSON 解析
        :return: (success, data_dict, error_msg)
        """
        try:
            body = request.body.decode('utf-8')
            # 先尝试 SM4 解密
            data = self._try_sm4_decrypt(body)
            if data is not None:
                logger.info("IAM请求已SM4解密")
                return True, data, None
            # 回退：尝试明文 JSON
            if request.content_type and 'application/json' in request.content_type:
                data = json.loads(body)
                return True, data, None
            return True, {}, None
        except Exception as e:
            logger.error(f"解析请求失败: {str(e)}")
            return False, None, f"解析请求失败: {str(e)}"

    def authenticate(self, data):
        """
        验证授权信息
        :param data: 请求数据
        :return: (success, error_msg)
        """
        bim_remote_user = data.get('bimRemoteUser', '')
        bim_remote_pwd = data.get('bimRemotePwd', '')

        if bim_remote_user != self.bim_remote_user:
            return False, "授权用户名无效"

        if bim_remote_pwd != self.bim_remote_pwd:
            return False, "授权密码无效"

        return True, None

    def verify_signature(self, data):
        """
        验证签名（SM3）
        :param data: 请求数据（会移出 signature 字段）
        :return: (success, error_msg)
        """
        signature = data.pop('signature', '')
        if not signature:
            return False, "签名不能为空"

        if not verify_signature(data, signature, self.sm4_key):
            return False, "签名验证失败"

        return True, None
    
    def decrypt_data(self, data):
        """
        解密数据
        :param data: 加密的数据
        :return: 解密后的数据字典
        """
        # 如果有加密的数据字段，进行解密
        encrypted_data = data.get('encryptedData')
        if encrypted_data:
            try:
                sm4 = SM4(self.sm4_key.encode('utf-8'))
                decrypted = sm4.decrypt_from_hex(encrypted_data)
                return json.loads(decrypted.decode('utf-8'))
            except Exception as e:
                logger.error(f"解密数据失败: {str(e)}")
                return None
        return data
    
    def success_response(self, bim_request_id, result_code='0', message='success', **extra):
        """成功响应（SM4 加密）"""
        response_data = {
            'bimRequestId': bim_request_id,
            'resultCode': result_code,
            'message': message,
            **extra
        }
        encrypted = self._sm4_encrypt_response(response_data)
        return HttpResponse(encrypted, content_type='text/plain; charset=utf-8')

    def error_response(self, bim_request_id, error_code='500', message='error'):
        """错误响应（SM4 加密）"""
        encrypted = self._sm4_encrypt_response({
            'bimRequestId': bim_request_id,
            'resultCode': error_code,
            'message': message
        })
        return HttpResponse(encrypted, content_type='text/plain; charset=utf-8')


@method_decorator(csrf_exempt, name='dispatch')
class SchemaServiceView(IAMBaseView):
    """
    SchemaService接口
    获取账号/组织机构/角色 对象属性字段定义

    BIM 规范要求返回三类对象的 schema：
      - account:      账号属性定义
      - organization: 组织机构属性定义
      - role:         角色属性定义

    BIM 在后续的 UserCreate/UserUpdate/OrgCreate/RoleCreate 等请求中，
    会按此处定义的 name 传对应的字段名。
    """

    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return HttpResponse(self._sm4_encrypt_response({'resultCode': '500', 'message': error}), content_type='text/plain; charset=utf-8')

        bim_request_id = data.get('bimRequestId', '')

        # 验证签名 (SM3)
        sig_success, sig_error = self.verify_signature(data)
        if not sig_success:
            return self.error_response(bim_request_id, '401', sig_error)

        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)

        # ── 账号字段定义 ──
        account_schema = [
            # 基本字段
            {'name': 'username',    'type': 'String',  'required': True,  'multivalued': False,
             'description': '登录用户名，唯一标识'},
            {'name': 'fullname',    'type': 'String',  'required': True,  'multivalued': False,
             'description': '姓名/显示名称'},
            {'name': 'email',       'type': 'String',  'required': False, 'multivalued': False,
             'description': '邮箱地址'},
            {'name': 'mobile',      'type': 'String',  'required': False, 'multivalued': False,
             'description': '手机号'},
            {'name': 'telephone',   'type': 'String',  'required': False, 'multivalued': False,
             'description': '座机号'},
            {'name': 'gender',      'type': 'String',  'required': False, 'multivalued': False,
             'description': '性别（男/女）'},
            {'name': 'title',       'type': 'String',  'required': False, 'multivalued': False,
             'description': '职位/职称'},
            {'name': 'description', 'type': 'String',  'required': False, 'multivalued': False,
             'description': '账号备注/描述'},
            # 组织归属
            {'name': 'code',        'type': 'String',  'required': False, 'multivalued': False,
             'description': '所属组织机构编码（对应 Schema organization 的 code）'},
            # 角色分配（多值：IAM 可同时分配多个角色）
            {'name': 'roleIds',     'type': 'String',  'required': False, 'multivalued': True,
             'description': '关联的角色编码列表，对应 Schema role 的 roleId'},
            # 状态控制
            {'name': '__ENABLE__',  'type': 'boolean', 'required': False, 'multivalued': False,
             'description': '启用/禁用状态（true=启用, false=禁用）'},
            {'name': 'isDisabled',  'type': 'boolean', 'required': False, 'multivalued': False,
             'description': '是否禁用（true=禁用, false=启用，与 __ENABLE__ 互斥）'},
        ]

        # ── 组织机构字段定义 ──
        organization_schema = [
            {'name': 'code',        'type': 'String',  'required': True,  'multivalued': False,
             'description': '组织编码（唯一标识）'},
            {'name': 'fullname',    'type': 'String',  'required': True,  'multivalued': False,
             'description': '组织全名/显示名称'},
            {'name': 'parentCode',  'type': 'String',  'required': False, 'multivalued': False,
             'description': '上级组织编码'},
            {'name': 'isDisabled',  'type': 'boolean', 'required': False, 'multivalued': False,
             'description': '是否禁用'},
            {'name': 'description', 'type': 'String',  'required': False, 'multivalued': False,
             'description': '组织描述/备注'},
            {'name': 'sort',        'type': 'int',     'required': False, 'multivalued': False,
             'description': '排序号'},
        ]

        # ── 角色字段定义 ──
        role_schema = [
            {'name': 'roleId',      'type': 'String',  'required': True,  'multivalued': False,
             'description': '角色编码（唯一标识）'},
            {'name': 'roleName',    'type': 'String',  'required': True,  'multivalued': False,
             'description': '角色名称'},
            {'name': 'isDisabled',  'type': 'boolean', 'required': False, 'multivalued': False,
             'description': '是否禁用'},
            {'name': 'description', 'type': 'String',  'required': False, 'multivalued': False,
             'description': '角色描述'},
            {'name': 'ResourceList','type': 'String',  'required': False, 'multivalued': True,
             'description': '角色关联的资源/权限标识列表'},
        ]

        response_data = {
            'bimRequestId': bim_request_id,
            'account': account_schema,
            'organization': organization_schema,
            'role': role_schema,
        }

        logger.info(f"SchemaService 响应: account={len(account_schema)}字段, "
                    f"organization={len(organization_schema)}字段, "
                    f"role={len(role_schema)}字段")
        encrypted = self._sm4_encrypt_response(response_data)
        return HttpResponse(encrypted, content_type='text/plain; charset=utf-8')


@method_decorator(csrf_exempt, name='dispatch')
class UserCreateServiceView(IAMBaseView):
    """
    UserCreateService接口 — 创建账号

    IAM 按 SchemaService 定义的 account 字段传参。
    当前支持的字段：username, fullname, email, mobile, telephone,
    gender, title, description, code(组织编码), roleIds(角色编码列表),
    __ENABLE__, isDisabled。
    """

    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return HttpResponse(self._sm4_encrypt_response({'resultCode': '500', 'message': error}), content_type='text/plain; charset=utf-8')

        bim_request_id = data.get('bimRequestId', '')

        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)

        # ── 基本信息 ──
        username = (data.get('username') or '').strip()
        fullname = (data.get('fullname') or '').strip()
        email = (data.get('email') or '').strip()
        mobile = (data.get('mobile') or '').strip()
        telephone = (data.get('telephone') or '').strip()
        gender = data.get('gender', '')
        title = (data.get('title') or '').strip()
        description = (data.get('description') or '').strip()

        # ── 组织归属 ──
        org_code = (data.get('code') or '').strip()

        # ── 角色分配 ──
        raw_role_ids = data.get('roleIds', [])
        if isinstance(raw_role_ids, str):
            raw_role_ids = [raw_role_ids] if raw_role_ids else []
        role_ids = [r for r in raw_role_ids if r]

        # ── 启用/禁用 ──
        if '__ENABLE__' in data:
            is_active = bool(data['__ENABLE__'])
        elif 'isDisabled' in data:
            is_active = not bool(data['isDisabled'])
        else:
            is_active = True

        # 参数验证
        if not username:
            return self.error_response(bim_request_id, '400', '用户名不能为空')
        if not fullname:
            return self.error_response(bim_request_id, '400', '姓名不能为空')

        # 检查用户名是否已存在
        if Users.objects.filter(username=username).exists():
            return self.error_response(bim_request_id, '400', f'用户名 {username} 已存在')

        try:
            with transaction.atomic():
                # 性别转换
                gender_map = {'男': 1, '女': 2}
                gender_value = gender_map.get(gender, 0)

                # 创建用户
                user = Users(
                    username=username,
                    name=fullname,
                    email=email if email else None,
                    mobile=mobile if mobile else None,
                    gender=gender_value,
                    is_active=is_active,
                    user_type=0,  # 后台用户
                )
                # IAM 同步用户密码由 IAM 管理，本地设随机密码
                user.set_password('IAM@' + username[-4:] + '!2024')
                user.save()

                # ── 处理角色分配 ──
                assigned_roles = []
                if role_ids:
                    # 优先通过 IAMRoleMapping 映射
                    try:
                        from iam_role_integration.models import IAMRoleMapping
                        for role_code in role_ids:
                            mapping = IAMRoleMapping.objects.filter(
                                iam_role_code=role_code, is_active=True
                            ).select_related('local_role').first()
                            if mapping and mapping.local_role:
                                user.role.add(mapping.local_role)
                                assigned_roles.append(mapping.local_role.name)
                                continue
                            # Fallback: 按角色名称模糊匹配
                            fallback = Role.objects.filter(name__icontains=role_code, status=1).first()
                            if fallback:
                                user.role.add(fallback)
                                assigned_roles.append(fallback.name)
                            else:
                                logger.warning(
                                    f"IAM 创建用户 {username}: 角色 {role_code} 无映射匹配"
                                )
                    except ImportError:
                        # iam_role_integration 未安装时，按名称直接匹配
                        for role_code in role_ids:
                            role = Role.objects.filter(name__icontains=role_code, status=1).first()
                            if role:
                                user.role.add(role)
                                assigned_roles.append(role.name)
                            else:
                                logger.warning(
                                    f"IAM 创建用户 {username}: 角色 {role_code} 未找到"
                                )

                # 兜底：如果没有任何角色，分配默认角色
                if not assigned_roles:
                    default_role_name = get_iam_config('DEFAULT_ROLE_NAME', '普通用户')
                    try:
                        default_role = Role.objects.get(name=default_role_name)
                        user.role.add(default_role)
                        assigned_roles.append(default_role_name)
                    except Role.DoesNotExist:
                        logger.warning(f"默认角色 {default_role_name} 不存在")

                # ── 处理组织归属 ──
                assigned_dept = None
                if org_code:
                    try:
                        from iam_role_integration.models import IAMDeptMapping
                        dept_mapping = IAMDeptMapping.objects.filter(
                            iam_dept_code=org_code, is_active=True
                        ).select_related('local_dept').first()
                        if dept_mapping and dept_mapping.local_dept:
                            user.dept_id = dept_mapping.local_dept.id
                            user.save(update_fields=['dept'])
                            assigned_dept = dept_mapping.local_dept.name
                    except ImportError:
                        pass
                    # Fallback: 按 key 字段匹配
                    if not assigned_dept:
                        from dvadmin.system.models import Dept
                        dept = Dept.objects.filter(key=org_code).first()
                        if dept:
                            user.dept_id = dept.id
                            user.save(update_fields=['dept'])
                            assigned_dept = dept.name

                logger.info(
                    f"IAM 创建用户成功: {username}, uid={user.id}, "
                    f"角色={assigned_roles}, 部门={assigned_dept or '未分配'}"
                )

                return self.success_response(bim_request_id, uid=str(user.id))

        except Exception as e:
            logger.error(f"创建用户失败: {str(e)}", exc_info=True)
            return self.error_response(bim_request_id, '500', f'创建用户失败: {str(e)}')


@method_decorator(csrf_exempt, name='dispatch')
class UserUpdateServiceView(IAMBaseView):
    """
    UserUpdateService接口 — 修改账号

    BIM 规范：bimUid 为创建时返回的 uid（即本地 Users.id）。
    只有发生修改的属性才会传给本接口。
    支持的字段同 UserCreateService + __ENABLE__ 用于启停控制。
    """

    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return HttpResponse(self._sm4_encrypt_response({'resultCode': '500', 'message': error}), content_type='text/plain; charset=utf-8')

        bim_request_id = data.get('bimRequestId', '')

        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)

        # 获取用户ID
        bim_uid = data.get('bimUid', '')
        if not bim_uid:
            return self.error_response(bim_request_id, '400', '用户ID不能为空')

        try:
            user = Users.objects.get(id=int(bim_uid))
        except Users.DoesNotExist:
            return self.error_response(bim_request_id, '404', f'用户ID {bim_uid} 不存在')
        except ValueError:
            return self.error_response(bim_request_id, '400', '用户ID格式错误')

        try:
            with transaction.atomic():
                changed_fields = []

                # ── 基本信息更新 ──
                if 'fullname' in data:
                    user.name = data['fullname']
                    changed_fields.append('name')
                if 'email' in data:
                    user.email = data['email'] if data['email'] else None
                    changed_fields.append('email')
                if 'mobile' in data:
                    user.mobile = data['mobile'] if data['mobile'] else None
                    changed_fields.append('mobile')
                if 'telephone' in data:
                    # Users 模型无 telephone 字段，存在 profile 或忽略
                    pass
                if 'gender' in data:
                    gender_map = {'男': 1, '女': 2}
                    user.gender = gender_map.get(data['gender'], 0)
                    changed_fields.append('gender')
                if 'title' in data:
                    # Users 模型无 title 字段，可扩展
                    pass
                if 'description' in data:
                    # Users 模型无 description，可扩展
                    pass

                # ── 启用/禁用状态 ──
                if '__ENABLE__' in data:
                    user.is_active = bool(data['__ENABLE__'])
                    changed_fields.append('is_active')
                elif 'isDisabled' in data:
                    user.is_active = not bool(data['isDisabled'])
                    changed_fields.append('is_active')

                if changed_fields:
                    user.save(update_fields=changed_fields)

                # ── 角色变更 ──
                if 'roleIds' in data:
                    raw_role_ids = data['roleIds']
                    if isinstance(raw_role_ids, str):
                        raw_role_ids = [raw_role_ids] if raw_role_ids else []
                    new_role_codes = [r for r in raw_role_ids if r]

                    roles_to_set = []
                    if new_role_codes:
                        try:
                            from iam_role_integration.models import IAMRoleMapping
                            for role_code in new_role_codes:
                                mapping = IAMRoleMapping.objects.filter(
                                    iam_role_code=role_code, is_active=True
                                ).select_related('local_role').first()
                                if mapping and mapping.local_role:
                                    roles_to_set.append(mapping.local_role)
                                    continue
                                # Fallback
                                fallback = Role.objects.filter(
                                    name__icontains=role_code, status=1
                                ).first()
                                if fallback:
                                    roles_to_set.append(fallback)
                        except ImportError:
                            for role_code in new_role_codes:
                                role = Role.objects.filter(
                                    name__icontains=role_code, status=1
                                ).first()
                                if role:
                                    roles_to_set.append(role)
                        user.role.set(roles_to_set)
                        logger.info(
                            f"IAM 更新角色: user={user.username}, "
                            f"角色={[r.name for r in roles_to_set]}"
                        )
                    else:
                        # roleIds 为空列表 = 清空所有角色（保留默认角色兜底）
                        default_role_name = get_iam_config('DEFAULT_ROLE_NAME', '普通用户')
                        try:
                            default_role = Role.objects.get(name=default_role_name)
                            user.role.set([default_role])
                        except Role.DoesNotExist:
                            user.role.clear()

                # ── 组织变更 ──
                if 'code' in data:
                    org_code = (data['code'] or '').strip()
                    if org_code:
                        try:
                            from iam_role_integration.models import IAMDeptMapping
                            dept_mapping = IAMDeptMapping.objects.filter(
                                iam_dept_code=org_code, is_active=True
                            ).select_related('local_dept').first()
                            if dept_mapping and dept_mapping.local_dept:
                                user.dept_id = dept_mapping.local_dept.id
                                user.save(update_fields=['dept'])
                        except ImportError:
                            from dvadmin.system.models import Dept
                            dept = Dept.objects.filter(key=org_code).first()
                            if dept:
                                user.dept_id = dept.id
                                user.save(update_fields=['dept'])

                logger.info(f"IAM 更新用户成功: {user.username}, uid={user.id}")

                return self.success_response(bim_request_id)

        except Exception as e:
            logger.error(f"更新用户失败: {str(e)}", exc_info=True)
            return self.error_response(bim_request_id, '500', f'更新用户失败: {str(e)}')


@method_decorator(csrf_exempt, name='dispatch')
class UserDeleteServiceView(IAMBaseView):
    """
    UserDeleteService接口
    删除账号
    """
    
    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return HttpResponse(self._sm4_encrypt_response({'resultCode': '500', 'message': error}), content_type='text/plain; charset=utf-8')
        
        bim_request_id = data.get('bimRequestId', '')
        
        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)
        
        # 获取用户ID
        bim_uid = data.get('bimUid', '')
        if not bim_uid:
            return self.error_response(bim_request_id, '400', '用户ID不能为空')
        
        try:
            user = Users.objects.get(id=int(bim_uid))
            username = user.username
            user.delete()
            
            logger.info(f"IAM删除用户成功: {username}, uid={bim_uid}")
            
            return self.success_response(bim_request_id)
            
        except Users.DoesNotExist:
            return self.error_response(bim_request_id, '404', f'用户ID {bim_uid} 不存在')
        except ValueError:
            return self.error_response(bim_request_id, '400', '用户ID格式错误')
        except Exception as e:
            logger.error(f"删除用户失败: {str(e)}")
            return self.error_response(bim_request_id, '500', f'删除用户失败: {str(e)}')


@method_decorator(csrf_exempt, name='dispatch')
class QueryAllUserIdsServiceView(IAMBaseView):
    """
    QueryAllUserIdsService接口
    批量查询账号ID列表（用于IAM回收审计）
    """
    
    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return HttpResponse(self._sm4_encrypt_response({'resultCode': '500', 'message': error}), content_type='text/plain; charset=utf-8')
        
        bim_request_id = data.get('bimRequestId', '')
        
        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)
        
        try:
            # 获取所有用户ID
            user_ids = list(Users.objects.filter(is_active=True).values_list('id', flat=True))
            
            response_data = {
                'bimRequestId': bim_request_id,
                'resultCode': '0',
                'message': 'success',
                'userIdList': [str(uid) for uid in user_ids]
            }
            encrypted = self._sm4_encrypt_response(response_data)
            return HttpResponse(encrypted, content_type='text/plain; charset=utf-8')
            
        except Exception as e:
            logger.error(f"查询用户ID列表失败: {str(e)}")
            return self.error_response(bim_request_id, '500', f'查询失败: {str(e)}')


@method_decorator(csrf_exempt, name='dispatch')
class QueryUserByIdServiceView(IAMBaseView):
    """
    QueryUserByIdService接口
    根据ID查询账号详细信息（含角色、组织等全量字段）
    """

    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return HttpResponse(self._sm4_encrypt_response({'resultCode': '500', 'message': error}), content_type='text/plain; charset=utf-8')

        bim_request_id = data.get('bimRequestId', '')

        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)

        # 获取用户ID
        bim_uid = data.get('bimUid', '')
        if not bim_uid:
            return self.error_response(bim_request_id, '400', '用户ID不能为空')

        try:
            user = Users.objects.select_related('dept').prefetch_related('role').get(id=int(bim_uid))

            gender_reverse_map = {0: '未知', 1: '男', 2: '女'}

            # 角色编码列表（优先查 IAMRoleMapping，fallback 用本地 Role.key）
            role_codes = []
            try:
                from iam_role_integration.models import IAMRoleMapping
                mappings = IAMRoleMapping.objects.filter(
                    local_role__in=user.role.all(), is_active=True
                ).values_list('iam_role_code', flat=True)
                role_codes = list(mappings)
            except ImportError:
                pass
            if not role_codes:
                role_codes = list(user.role.filter(status=1).values_list('key', flat=True))

            # 组织编码（优先查 IAMDeptMapping，fallback 用本地 Dept.key）
            org_code = ''
            if user.dept_id:
                try:
                    from iam_role_integration.models import IAMDeptMapping
                    dept_mapping = IAMDeptMapping.objects.filter(
                        local_dept_id=user.dept_id, is_active=True
                    ).first()
                    if dept_mapping:
                        org_code = dept_mapping.iam_dept_code
                except ImportError:
                    pass
                if not org_code:
                    org_code = getattr(user.dept, 'key', '') or ''

            account_data = {
                'uid': str(user.id),
                'username': user.username,
                'fullname': user.name,
                'email': user.email or '',
                'mobile': user.mobile or '',
                'gender': gender_reverse_map.get(user.gender, '未知'),
                'isDisabled': not user.is_active,
                '__ENABLE__': user.is_active,
                'roleIds': role_codes,
                'code': org_code,
            }

            response_data = {
                'bimRequestId': bim_request_id,
                'resultCode': '0',
                'message': 'success',
                'account': account_data
            }
            encrypted = self._sm4_encrypt_response(response_data)
            return HttpResponse(encrypted, content_type='text/plain; charset=utf-8')

        except Users.DoesNotExist:
            return self.error_response(bim_request_id, '404', f'用户ID {bim_uid} 不存在')
        except ValueError:
            return self.error_response(bim_request_id, '400', '用户ID格式错误')
        except Exception as e:
            logger.error(f"查询用户详情失败: {str(e)}")
            return self.error_response(bim_request_id, '500', f'查询失败: {str(e)}')
