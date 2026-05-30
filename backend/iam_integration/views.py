"""
IAM 数据同步接口视图
实现BIM数据同步接口：SchemaService、UserCreateService、UserUpdateService、UserDeleteService等
"""
import json
import logging
from django.views import View
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.db import transaction

from dvadmin.system.models import Users, Role
from .config import get_iam_config
from .crypto import SM4, SM3, generate_signature, verify_signature

logger = logging.getLogger(__name__)


class IAMBaseView(View):
    """IAM接口基类"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bim_remote_user = get_iam_config('BIM_REMOTE_USER')
        self.bim_remote_pwd = get_iam_config('BIM_REMOTE_PWD')
        self.sm4_key = get_iam_config('SM4_KEY')
    
    def parse_request(self, request):
        """
        解析请求
        :return: (success, data_dict, error_msg)
        """
        try:
            # 尝试解析JSON
            if request.content_type and 'application/json' in request.content_type:
                data = json.loads(request.body.decode('utf-8'))
            else:
                # 表单数据
                data = request.POST.dict() or {}
                # 也尝试从body获取JSON
                if request.body:
                    try:
                        data = json.loads(request.body.decode('utf-8'))
                    except:
                        pass
            
            return True, data, None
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
        验证签名
        :param data: 请求数据
        :return: (success, error_msg)
        """
        signature = data.get('signature', '')
        if not signature:
            return False, "签名不能为空"
        
        # 验证签名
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
        """成功响应"""
        response_data = {
            'bimRequestId': bim_request_id,
            'resultCode': result_code,
            'message': message,
            **extra
        }
        return JsonResponse(response_data)
    
    def error_response(self, bim_request_id, error_code='500', message='error'):
        """错误响应"""
        return JsonResponse({
            'bimRequestId': bim_request_id,
            'resultCode': error_code,
            'message': message
        })


@method_decorator(csrf_exempt, name='dispatch')
class SchemaServiceView(IAMBaseView):
    """
    SchemaService接口
    获取账号对象属性字段定义
    """
    
    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return JsonResponse({'resultCode': '500', 'message': error})
        
        bim_request_id = data.get('bimRequestId', '')
        
        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)
        
        # 返回账号字段定义
        account_schema = [
            {'name': 'username', 'type': 'String', 'required': True, 'multivalued': False},
            {'name': 'fullname', 'type': 'String', 'required': True, 'multivalued': False},
            {'name': 'email', 'type': 'String', 'required': False, 'multivalued': False},
            {'name': 'mobile', 'type': 'String', 'required': False, 'multivalued': False},
            {'name': 'gender', 'type': 'String', 'required': False, 'multivalued': False},
            {'name': 'isDisabled', 'type': 'boolean', 'required': False, 'multivalued': False},
        ]
        
        response_data = {
            'bimRequestId': bim_request_id,
            'account': account_schema,
        }
        
        logger.info(f"SchemaService响应: {response_data}")
        return JsonResponse(response_data)


@method_decorator(csrf_exempt, name='dispatch')
class UserCreateServiceView(IAMBaseView):
    """
    UserCreateService接口
    创建账号
    """
    
    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return JsonResponse({'resultCode': '500', 'message': error})
        
        bim_request_id = data.get('bimRequestId', '')
        
        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)
        
        # 获取账号信息
        username = data.get('username', '')
        fullname = data.get('fullname', '')
        email = data.get('email', '')
        mobile = data.get('mobile', '')
        gender = data.get('gender', '')
        is_disabled = data.get('isDisabled', False)
        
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
                    is_active=not is_disabled,
                    user_type=0,  # 后台用户
                )
                # 设置默认密码（IAM同步的用户密码由IAM管理）
                user.set_password('IAM@' + username[-4:] + '!2024')  # 临时密码
                user.save()
                
                # 添加默认角色
                default_role_name = get_iam_config('DEFAULT_ROLE_NAME', '普通用户')
                try:
                    default_role = Role.objects.get(name=default_role_name)
                    user.role.add(default_role)
                except Role.DoesNotExist:
                    logger.warning(f"默认角色 {default_role_name} 不存在")
                
                logger.info(f"IAM创建用户成功: {username}, uid={user.id}")
                
                return self.success_response(bim_request_id, uid=str(user.id))
                
        except Exception as e:
            logger.error(f"创建用户失败: {str(e)}")
            return self.error_response(bim_request_id, '500', f'创建用户失败: {str(e)}')


@method_decorator(csrf_exempt, name='dispatch')
class UserUpdateServiceView(IAMBaseView):
    """
    UserUpdateService接口
    修改账号
    """
    
    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return JsonResponse({'resultCode': '500', 'message': error})
        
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
                # 更新用户信息
                if 'fullname' in data:
                    user.name = data['fullname']
                if 'email' in data:
                    user.email = data['email'] if data['email'] else None
                if 'mobile' in data:
                    user.mobile = data['mobile'] if data['mobile'] else None
                if 'gender' in data:
                    gender_map = {'男': 1, '女': 2}
                    user.gender = gender_map.get(data['gender'], 0)
                
                # 启用/禁用状态
                if '__ENABLE__' in data:
                    user.is_active = data['__ENABLE__']
                elif 'isDisabled' in data:
                    user.is_active = not data['isDisabled']
                
                user.save()
                
                logger.info(f"IAM更新用户成功: {user.username}, uid={user.id}")
                
                return self.success_response(bim_request_id)
                
        except Exception as e:
            logger.error(f"更新用户失败: {str(e)}")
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
            return JsonResponse({'resultCode': '500', 'message': error})
        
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
            return JsonResponse({'resultCode': '500', 'message': error})
        
        bim_request_id = data.get('bimRequestId', '')
        
        # 验证授权
        auth_success, auth_error = self.authenticate(data)
        if not auth_success:
            return self.error_response(bim_request_id, '401', auth_error)
        
        try:
            # 获取所有用户ID
            user_ids = list(Users.objects.filter(is_active=True).values_list('id', flat=True))
            
            return JsonResponse({
                'bimRequestId': bim_request_id,
                'resultCode': '0',
                'message': 'success',
                'userIdList': [str(uid) for uid in user_ids]
            })
            
        except Exception as e:
            logger.error(f"查询用户ID列表失败: {str(e)}")
            return self.error_response(bim_request_id, '500', f'查询失败: {str(e)}')


@method_decorator(csrf_exempt, name='dispatch')
class QueryUserByIdServiceView(IAMBaseView):
    """
    QueryUserByIdService接口
    根据ID查询账号详细信息
    """
    
    def post(self, request):
        success, data, error = self.parse_request(request)
        if not success:
            return JsonResponse({'resultCode': '500', 'message': error})
        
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
            
            gender_reverse_map = {0: '未知', 1: '男', 2: '女'}
            
            account_data = {
                'uid': str(user.id),
                'username': user.username,
                'fullname': user.name,
                'email': user.email or '',
                'mobile': user.mobile or '',
                'gender': gender_reverse_map.get(user.gender, '未知'),
                'isDisabled': not user.is_active,
            }
            
            return JsonResponse({
                'bimRequestId': bim_request_id,
                'resultCode': '0',
                'message': 'success',
                'account': account_data
            })
            
        except Users.DoesNotExist:
            return self.error_response(bim_request_id, '404', f'用户ID {bim_uid} 不存在')
        except ValueError:
            return self.error_response(bim_request_id, '400', '用户ID格式错误')
        except Exception as e:
            logger.error(f"查询用户详情失败: {str(e)}")
            return self.error_response(bim_request_id, '500', f'查询失败: {str(e)}')
