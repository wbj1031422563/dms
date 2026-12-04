"""
IAM 角色缓存层
支持 Redis 和本地内存两种模式，提供缓存与降级策略

缓存策略：
- Redis 优先（如果启用）
- Redis 不可用 → 数据库查询 → 本地字典缓存
- 本地字典缓存 TTL 较短（5分钟），避免内存膨胀
"""
import logging
import time
import json
import threading
from typing import Dict, List, Optional, Any

from django.core.cache import cache as django_cache
from iam_role_integration.config import get_role_config
from iam_role_integration.exceptions import CacheBackendError

logger = logging.getLogger(__name__)

# ==================== 本地内存缓存（Redis 不可用时的降级方案） ====================


class LocalMemoryCache:
    """
    线程安全的本地内存缓存
    作为 Redis 不可用时的最后降级方案
    """
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.RLock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if entry['expire_at'] < time.time():
                del self._store[key]
                return None
            return entry['value']

    def set(self, key: str, value: Any, ttl: int = 300):
        with self._lock:
            self._store[key] = {
                'value': value,
                'expire_at': time.time() + ttl
            }

    def delete(self, key: str):
        with self._lock:
            self._store.pop(key, None)

    def clear(self):
        with self._lock:
            self._store.clear()

    def get_many(self, keys: List[str]) -> Dict[str, Any]:
        result = {}
        with self._lock:
            for key in keys:
                val = self.get(key)
                if val is not None:
                    result[key] = val
        return result

    def set_many(self, data: Dict[str, Any], ttl: int = 300):
        with self._lock:
            for key, value in data.items():
                self.set(key, value, ttl)


# 全局本地缓存实例
_local_cache = LocalMemoryCache()


# ==================== 角色缓存门面 ====================


class RoleCacheManager:
    """
    角色缓存管理器
    封装缓存读写逻辑，支持 Redis / Django Cache / 本地内存 三级降级
    """

    def __init__(self):
        self.use_redis = get_role_config('USE_REDIS_CACHE', False)
        self.cache_prefix = get_role_config('ROLE_CACHE_PREFIX', 'iam:role:user:')
        self.default_ttl = get_role_config('ROLE_CACHE_TTL', 1800)  # 30 分钟
        self.local_ttl = 300  # 本地内存降级 TTL 为 5 分钟

    def _make_key(self, identifier: str) -> str:
        """生成缓存键"""
        return f"{self.cache_prefix}{identifier}"

    def get_user_roles(self, user_id: int) -> Optional[List[Dict]]:
        """
        获取用户的 IAM 角色缓存
        :param user_id: 本地用户 ID
        :return: 角色列表或 None
        """
        cache_key = self._make_key(str(user_id))

        # 第 1 级: Redis / Django Cache
        if self.use_redis:
            try:
                cached = django_cache.get(cache_key)
                if cached is not None:
                    logger.debug(f"角色缓存命中 (Redis): user_id={user_id}")
                    return cached
            except Exception as e:
                logger.warning(f"Redis 缓存读取失败，降级到本地缓存: {str(e)}")

        # 第 2 级: 本地内存缓存
        local_val = _local_cache.get(cache_key)
        if local_val is not None:
            logger.debug(f"角色缓存命中 (本地内存): user_id={user_id}")
            return local_val

        # 第 3 级: 数据库查询（由调用方处理，这里返回 None 表示未命中）
        logger.debug(f"角色缓存未命中: user_id={user_id}")
        return None

    def set_user_roles(self, user_id: int, roles: List[Dict], ttl: int = None):
        """
        缓存用户的 IAM 角色
        :param user_id: 本地用户 ID
        :param roles: 角色列表
        :param ttl: 过期时间（秒），默认使用配置值
        """
        if ttl is None:
            ttl = self.default_ttl

        cache_key = self._make_key(str(user_id))

        # 写入 Redis
        if self.use_redis:
            try:
                django_cache.set(cache_key, roles, ttl)
            except Exception as e:
                logger.warning(f"Redis 缓存写入失败，仅写入本地缓存: {str(e)}")

        # 始终写本地缓存作为降级保障
        _local_cache.set(cache_key, roles, min(ttl, self.local_ttl))

        logger.debug(f"角色缓存已更新: user_id={user_id}, roles={len(roles)}, ttl={ttl}s")

    def delete_user_roles(self, user_id: int):
        """清除用户的角色缓存"""
        cache_key = self._make_key(str(user_id))

        if self.use_redis:
            try:
                django_cache.delete(cache_key)
            except Exception:
                pass

        _local_cache.delete(cache_key)
        logger.debug(f"角色缓存已清除: user_id={user_id}")

    def flush_all(self):
        """清空所有角色缓存（谨慎使用）"""
        _local_cache.clear()
        logger.warning("所有角色缓存已清空")

    def get_batch_user_roles(self, user_ids: List[int]) -> Dict[int, List[Dict]]:
        """
        批量获取用户角色缓存
        :param user_ids: 用户 ID 列表
        :return: {user_id: [roles], ...}
        """
        result = {}

        for user_id in user_ids:
            roles = self.get_user_roles(user_id)
            if roles is not None:
                result[user_id] = roles

        return result

    def get_mapping_cache(self, iam_role_code: str) -> Optional[Dict]:
        """
        获取角色映射缓存
        :param iam_role_code: IAM 角色编码
        :return: 映射信息或 None
        """
        cache_key = f"iam:role:mapping:{iam_role_code}"

        # 尝试 Redis
        if self.use_redis:
            try:
                return django_cache.get(cache_key)
            except Exception:
                pass

        # 尝试本地
        return _local_cache.get(cache_key)

    def set_mapping_cache(self, iam_role_code: str, mapping_info: Dict, ttl: int = 3600):
        """缓存角色映射信息"""
        cache_key = f"iam:role:mapping:{iam_role_code}"

        if self.use_redis:
            try:
                django_cache.set(cache_key, mapping_info, ttl)
            except Exception:
                pass

        _local_cache.set(cache_key, mapping_info, min(ttl, self.local_ttl))

    def delete_mapping_cache(self, iam_role_code: str):
        """清除单个 IAM 角色映射缓存。"""
        cache_key = f"iam:role:mapping:{iam_role_code}"
        if self.use_redis:
            try:
                django_cache.delete(cache_key)
            except Exception:
                pass
        _local_cache.delete(cache_key)


# 创建全局缓存管理器实例
role_cache_manager = RoleCacheManager()
