"""
IAM 角色服务模块
负责与 IAM 认证中心交互，获取用户角色、角色列表等信息
复用 iam_integration 的加密通道和认证模式
"""
import requests
import logging
import time
from typing import Dict, List, Tuple, Optional

from iam_integration.config import get_iam_config
from iam_integration.crypto import sm4_encrypt, sm4_decrypt
from iam_role_integration.config import get_role_url, get_role_config
from iam_role_integration.exceptions import (
    IAMConnectionError,
    IAMAuthenticationError,
    IAMRoleNotFoundError
)

logger = logging.getLogger(__name__)


# ==================== IAM 角色数据格式定义 ====================
# 约定 IAM 返回的角色数据格式示例:
# {
#     "code": 0,
#     "data": {
#         "roles": [
#             {
#                 "roleCode": "DEPT_MANAGER",
#                 "roleName": "部门经理",
#                 "roleType": "org",
#                 "grantTime": "2024-01-15T10:30:00",
#                 "expireTime": null
#             },
#             ...
#         ]
#     }
# }


class IAMRoleService:
    """
    IAM 角色服务
    处理与 IAM 认证中心的角色相关交互
    """

    def __init__(self):
        self.iam_host = get_iam_config('IAM_HOST')
        self.app_id = get_iam_config('APP_ID')
        self.entity_id = get_iam_config('ENTITY_ID')
        self.timeout = get_role_config('IAM_REQUEST_TIMEOUT', 15)
        self.max_retries = get_role_config('MAX_RETRIES', 2)
        self.retry_delay = get_role_config('RETRY_DELAY', 0.5)

    # ==================== 底层请求 ====================

    def _post(self, url: str, params: dict, timeout: int = None) -> Tuple[bool, Dict]:
        """
        发送 POST 请求到 IAM，含重试机制
        :param url: 完整 URL
        :param params: 请求参数
        :param timeout: 超时时间
        :return: (success, response_data)
        """
        if timeout is None:
            timeout = self.timeout

        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
        }

        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                response = requests.post(
                    url, data=params, headers=headers,
                    timeout=timeout
                )
                response.raise_for_status()
                return True, response.json()

            except requests.Timeout:
                last_error = f"IAM 请求超时（{timeout}s）: {url}"
                logger.warning(f"第 {attempt + 1}/{self.max_retries + 1} 次: {last_error}")
            except requests.ConnectionError:
                last_error = f"IAM 连接失败: {url}"
                logger.warning(f"第 {attempt + 1}/{self.max_retries + 1} 次: {last_error}")
            except requests.RequestException as e:
                last_error = f"IAM 请求异常: {str(e)}"
                logger.error(f"第 {attempt + 1}/{self.max_retries + 1} 次: {last_error}")
            except Exception as e:
                last_error = f"IAM 未知异常: {str(e)}"
                logger.error(f"第 {attempt + 1}/{self.max_retries + 1} 次: {last_error}")

            if attempt < self.max_retries:
                time.sleep(self.retry_delay * (attempt + 1))

        return False, {'message': last_error}

    def _get(self, url: str, params: dict, timeout: int = None) -> Tuple[bool, Dict]:
        """
        发送 GET 请求到 IAM，含重试机制
        """
        if timeout is None:
            timeout = self.timeout

        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                response = requests.get(
                    url, params=params, timeout=timeout
                )
                response.raise_for_status()
                return True, response.json()

            except requests.Timeout:
                last_error = f"IAM 请求超时（{timeout}s）"
            except requests.ConnectionError:
                last_error = f"IAM 连接失败"
            except requests.RequestException as e:
                last_error = f"IAM 请求异常: {str(e)}"
            except Exception as e:
                last_error = f"IAM 未知异常: {str(e)}"

            if attempt < self.max_retries:
                time.sleep(self.retry_delay * (attempt + 1))

        return False, {'message': last_error}

    # ==================== 角色获取接口 ====================

    def get_user_roles(self, token_id: str, remote_ip: str) -> Tuple[bool, List[Dict]]:
        """
        获取用户在 IAM 中的角色列表
        :param token_id: IAM 认证票据
        :param remote_ip: 客户端 IP
        :return: (success, roles_list)

        期望 IAM 返回格式:
        {
            "code": 0,
            "data": {
                "roles": [
                    {
                        "roleCode": "ROLE_CODE",
                        "roleName": "角色名称",
                        "roleType": "app",
                        "grantTime": "2024-01-01T00:00:00",
                        "expireTime": null
                    }
                ]
            }
        }
        """
        url = get_role_url('get_user_roles')

        params = {
            'appId': self.app_id,
            'tokenId': token_id,
            'remoteIp': remote_ip,
        }

        start_time = time.time()
        success, result = self._post(url, params)
        elapsed = time.time() - start_time

        if not success:
            logger.error(f"获取 IAM 用户角色失败: {result.get('message')}, 耗时={elapsed:.2f}s")
            return False, []

        # 解析角色列表
        data = result.get('data', {})
        roles = data.get('roles', [])

        logger.info(
            f"获取 IAM 用户角色成功: 共 {len(roles)} 个角色, 耗时={elapsed:.2f}s"
        )
        return True, roles

    def get_all_roles(self) -> Tuple[bool, List[Dict]]:
        """
        获取 IAM 系统中所有可用的角色定义
        用于管理员配置角色映射表时的参考
        :return: (success, roles_list)
        """
        url = get_role_url('get_all_roles')

        params = {
            'appId': self.app_id,
            'entityId': self.entity_id,
        }

        success, result = self._get(url, params)

        if not success:
            logger.error(f"获取 IAM 全部角色失败: {result.get('message')}")
            return False, []

        data = result.get('data', {})
        roles = data.get('roles', [])

        logger.info(f"获取 IAM 全部角色成功: 共 {len(roles)} 个角色")
        return True, roles

    def get_role_detail(self, role_code: str) -> Tuple[bool, Optional[Dict]]:
        """
        获取 IAM 中某个角色的详细信息
        :param role_code: IAM 角色编码
        :return: (success, role_detail)
        """
        url = get_role_url('get_role_detail')

        params = {
            'appId': self.app_id,
            'roleCode': role_code,
        }

        success, result = self._post(url, params)

        if not success:
            logger.error(f"获取 IAM 角色详情失败 [{role_code}]: {result.get('message')}")
            return False, None

        data = result.get('data', {})
        logger.info(f"获取 IAM 角色详情成功: {role_code}")
        return True, data

    def get_user_roles_with_attributes(
        self, token_id: str, remote_ip: str
    ) -> Tuple[bool, Dict]:
        """
        一次性获取用户角色和属性（如果 IAM 支持合并接口）
        这是一个优化接口，减少与 IAM 的交互次数

        :param token_id: IAM 认证票据
        :param remote_ip: 客户端 IP
        :return: (success, {roles: [...], attributes: {...}})
        """
        # 如果 IAM 支持一次性返回角色和属性，直接调用
        # 否则分别调用两个接口
        roles_success, roles = self.get_user_roles(token_id, remote_ip)

        if not roles_success:
            return False, {'roles': [], 'attributes': {}}

        # 注意：attributes 通常由 iam_integration.auth_service 获取
        # 这里只返回角色部分，调用方自行合并
        return True, {
            'roles': roles,
            'attributes': {}  # 由调用方从 auth_service 补充
        }

    def batch_get_user_roles(
        self, user_list: List[Dict], remote_ip: str
    ) -> Dict[str, List[Dict]]:
        """
        批量获取多个用户的角色
        用于管理后台的角色批量同步功能

        :param user_list: [{'username': 'xxx', 'tokenId': 'yyy'}, ...]
        :param remote_ip: 客户端 IP
        :return: {username: [roles], ...}
        """
        result_map = {}

        for user_info in user_list:
            username = user_info.get('username', 'unknown')
            token_id = user_info.get('tokenId', '')

            if not token_id:
                logger.warning(f"批量获取角色: 用户 {username} 无 tokenId，跳过")
                result_map[username] = []
                continue

            success, roles = self.get_user_roles(token_id, remote_ip)
            result_map[username] = roles if success else []

        return result_map

    # ==================== 角色校验 ====================

    def validate_role_mapping(self, iam_role_code: str) -> Tuple[bool, Optional[str]]:
        """
        校验 IAM 角色编码在本地是否有有效映射
        :param iam_role_code: IAM 角色编码
        :return: (is_valid, local_role_name)
        """
        from iam_role_integration.models import IAMRoleMapping

        try:
            mapping = IAMRoleMapping.objects.get(
                iam_role_code=iam_role_code,
                is_active=True
            )
            return True, mapping.local_role.name
        except IAMRoleMapping.DoesNotExist:
            return False, None
        except IAMRoleMapping.MultipleObjectsReturned:
            logger.warning(f"IAM 角色 [{iam_role_code}] 存在多个有效映射")
            mapping = IAMRoleMapping.objects.filter(
                iam_role_code=iam_role_code,
                is_active=True
            ).first()
            return True, mapping.local_role.name


# 创建全局服务实例
iam_role_service = IAMRoleService()
