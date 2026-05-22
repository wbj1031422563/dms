"""
聚合导出各子模块序列化器，便于 ``from task_input.serializers import ...`` 统一引用。
"""

from task_input.modules.productBasic.serializers import (
    ProductBasicCreateUpdateSerializer,
    ProductBasicSerializer,
)
from task_input.modules.vehicleInfo.serializers import (
    VehicleBasicCreateUpdateSerializer,
    VehicleBasicSerializer,
    VehicleModuleSerializer,
)

__all__ = [
    "ProductBasicSerializer",
    "ProductBasicCreateUpdateSerializer",
    "VehicleBasicSerializer",
    "VehicleBasicCreateUpdateSerializer",
    "VehicleModuleSerializer",
]
