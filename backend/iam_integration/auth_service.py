"""
IAM 统一认证服务模块
实现RESTful认证集成：认证、验证票据、获取用户信息、登出等
"""
import requests
import logging
from typing import Dict, Optional, Tuple
from urllib.parse import urljoin, urlencode

from .config import get_iam_config, get_auth_url, get_password_sm4_key
from .crypto import SM4, sm4_encrypt, sm4_decrypt

logger = logging.getLogger(__name__)


class IAMAuthService:
    """
    IAM统一认证服务
    处理与IAM认证中心的交互
    """
    
    def __init__(self):
        self.iam_host = get_iam_config('IAM_HOST')
        self.app_id = get_iam_config('APP_ID')
        self.entity_id = get_iam_config('ENTITY_ID')
        self.password_key = get_password_sm4_key()
    
    def _get_url(self, path_name: str) -> str:
        """获取认证接口URL"""
        return get_auth_url(path_name)
    
    def _encrypt_password(self, password: str) -> str:
        """
        加密密码（SM4）
        :param password: 明文密码
        :return: 加密后的密码（十六进制字符串）
        """
        try:
            return sm4_encrypt(password, self.password_key)
        except Exception as e:
            logger.error(f"密码加密失败: {str(e)}")
            raise
    
    def authenticate(self, username: str, password: str, remote_ip: str, 
                     auth_method: str = 'UsernamePassword') -> Tuple[bool, Dict]:
        """
        用户认证
        :param username: 用户名
        :param password: 密码
        :param remote_ip: 客户端IP
        :param auth_method: 认证方式
        :return: (success, response_data)
        """
        url = self._get_url('authenticate')
        
        # 加密密码
        encrypted_password = self._encrypt_password(password)
        
        params = {
            'appId': self.app_id,
            'userName': username,
            'password': encrypted_password,
            'authnMethod': auth_method,
            'remoteIp': remote_ip,
        }
        
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
        }
        
        try:
            response = requests.post(url, data=params, headers=headers, timeout=30)
            response.raise_for_status()
            result = response.json()
            
            if 'data' in result and 'tokenId' in result.get('data', {}):
                logger.info(f"IAM认证成功: username={username}")
                return True, result
            else:
                logger.warning(f"IAM认证失败: {result}")
                return False, result
                
        except requests.RequestException as e:
            logger.error(f"IAM认证请求失败: {str(e)}")
            return False, {'message': str(e)}
        except Exception as e:
            logger.error(f"IAM认证异常: {str(e)}")
            return False, {'message': str(e)}
    
    def is_token_valid(self, token_id: str, remote_ip: str) -> Tuple[bool, Dict]:
        """
        验证票据有效性
        :param token_id: 用户票据
        :param remote_ip: 客户端IP
        :return: (is_valid, response_data)
        """
        url = self._get_url('is_token_valid')
        
        params = {
            'appId': self.app_id,
            'tokenId': token_id,
            'remoteIp': remote_ip,
        }
        
        try:
            response = requests.post(url, data=params, timeout=30)
            response.raise_for_status()
            result = response.json()
            
            is_valid = result.get('data', {}).get('isValid', False)
            return is_valid, result
            
        except requests.RequestException as e:
            logger.error(f"验证票据请求失败: {str(e)}")
            return False, {'message': str(e)}
        except Exception as e:
            logger.error(f"验证票据异常: {str(e)}")
            return False, {'message': str(e)}
    
    def get_user_attributes(self, token_id: str, remote_ip: str, 
                           attribute_names: str = None) -> Tuple[bool, Dict]:
        """
        获取用户信息
        :param token_id: 用户票据
        :param remote_ip: 客户端IP
        :param attribute_names: 属性名列表（逗号分隔）
        :return: (success, user_info)
        """
        url = self._get_url('get_user_attributes')
        
        params = {
            'appId': self.app_id,
            'tokenId': token_id,
            'remoteIp': remote_ip,
        }
        
        if attribute_names:
            params['attributeNames'] = attribute_names
        
        try:
            response = requests.post(url, data=params, timeout=30)
            response.raise_for_status()
            result = response.json()
            
            if 'data' in result and 'attributes' in result.get('data', {}):
                return True, result
            else:
                return False, result
            
        except requests.RequestException as e:
            logger.error(f"获取用户信息请求失败: {str(e)}")
            return False, {'message': str(e)}
        except Exception as e:
            logger.error(f"获取用户信息异常: {str(e)}")
            return False, {'message': str(e)}
    
    def get_idp_token(self, remote_ip: str) -> Tuple[bool, Dict]:
        """
        获取IAM票据（用于已登录用户的SSO）
        :param remote_ip: 客户端IP
        :return: (success, response_data)
        """
        url = self._get_url('get_idp_token')
        
        params = {
            'appId': self.app_id,
            'remoteIp': remote_ip,
        }
        
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            result = response.json()
            
            if 'data' in result and result.get('data', {}).get('isValid'):
                return True, result
            else:
                return False, result
            
        except requests.RequestException as e:
            logger.error(f"获取IAM票据请求失败: {str(e)}")
            return False, {'message': str(e)}
        except Exception as e:
            logger.error(f"获取IAM票据异常: {str(e)}")
            return False, {'message': str(e)}
    
    def get_set_cookie_url(self, token_id: str, remote_ip: str) -> str:
        """
        生成 setIDPCookie URL，供前端调用以写入SSO Cookie到浏览器。
        :param token_id: 认证后获取的票据
        :param remote_ip: 客户端IP
        :return: setIDPCookie 完整URL
        """
        url = self._get_url('set_idp_cookie')
        
        params = {
            'appId': self.app_id,
            'tokenId': token_id,
            'jsonpCallback': 'Token',
            'remoteIp': remote_ip,
        }
        
        return f"{url}?{urlencode(params)}"
    
    def get_logout_url(self, redirect_url: str, redirect_to_login: bool = True) -> str:
        """
        获取全局登出URL
        :param redirect_url: 登出后跳转地址
        :param redirect_to_login: 是否直接跳转
        :return: 登出URL
        """
        url = self._get_url('global_logout')
        
        params = {
            'redirctToUrl': redirect_url,
            'redirectToLogin': str(redirect_to_login).lower(),
            'entityId': self.entity_id,
        }
        
        return f"{url}?{urlencode(params)}"
    
    def send_sms_code(self, username: str, remote_ip: str) -> Tuple[bool, Dict]:
        """
        发送短信验证码
        :param username: 用户名
        :param remote_ip: 客户端IP
        :return: (success, response_data)
        """
        url = self._get_url('send_sms_code')
        
        params = {
            'appId': self.app_id,
            'userName': username,
            'remoteIp': remote_ip,
        }
        
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
        }
        
        try:
            response = requests.post(url, data=params, headers=headers, timeout=30)
            response.raise_for_status()
            result = response.json()
            
            if result.get('code') == 0:
                return True, result
            else:
                return False, result
            
        except requests.RequestException as e:
            logger.error(f"发送短信验证码请求失败: {str(e)}")
            return False, {'message': str(e)}
        except Exception as e:
            logger.error(f"发送短信验证码异常: {str(e)}")
            return False, {'message': str(e)}
    
    def full_authenticate(self, username: str, password: str, remote_ip: str) -> Tuple[bool, Optional[Dict]]:
        """
        完整认证流程
        1. 认证获取tokenId
        2. 验证tokenId
        3. 获取用户信息
        
        :param username: 用户名
        :param password: 密码
        :param remote_ip: 客户端IP
        :return: (success, user_attributes or error_info)
        """
        # Step 1: 认证
        auth_success, auth_result = self.authenticate(username, password, remote_ip)
        
        if not auth_success:
            return False, auth_result
        
        token_id = auth_result.get('data', {}).get('tokenId')
        if not token_id:
            return False, {'message': '认证成功但未获取到tokenId'}
        
        # Step 2: 验证票据
        valid, _ = self.is_token_valid(token_id, remote_ip)
        if not valid:
            return False, {'message': '票据验证失败'}
        
        # Step 3: 获取用户信息
        success, user_result = self.get_user_attributes(token_id, remote_ip)
        if not success:
            return False, user_result
        
        attributes = user_result.get('data', {}).get('attributes', {})
        
        return True, {
            'tokenId': token_id,
            'attributes': attributes,
        }


# 创建全局服务实例
iam_auth_service = IAMAuthService()
