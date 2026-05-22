"""
task_input 应用根 models：须在此导出模型类，供 Django Admin、列权限「自动匹配」等通过
``get_model_from_app('task_input')`` 发现子模块中的表。
"""

from task_input.modules.productBasic.models import ProductBasic
from task_input.modules.vehicleInfo.models import VehicleBasic, VehicleModule

__all__ = ["ProductBasic", "VehicleBasic", "VehicleModule"]
