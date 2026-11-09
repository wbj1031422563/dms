"""统一认证运行时 Provider 组装。

这里只组装适配器，不读取或返回 secret，也不在导入时发起外部请求。
真实 OA 票据仍由专用 OA 入站视图处理，避免通用匿名入口直接暴露票据换身份能力。
"""

from .coordinator import AuthCoordinator
from .providers.iam import IamRestProvider
from .providers.local import LocalProvider
from .providers.oa import OaBrokerProvider
from .registry import ProviderRegistry


def build_default_registry() -> ProviderRegistry:
    """返回 DMS 当前统一认证 Provider 集合。"""

    return ProviderRegistry(
        (
            LocalProvider(),
            IamRestProvider(),
            OaBrokerProvider(),
        )
    )


def get_default_coordinator() -> AuthCoordinator:
    """创建一次请求范围内的认证编排器，不共享请求状态。"""

    return AuthCoordinator(build_default_registry())
