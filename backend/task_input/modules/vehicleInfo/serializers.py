from __future__ import annotations

from typing import Any, Dict, List

from rest_framework import serializers

from dvadmin.utils.serializers import CustomModelSerializer
from task_input.modules.vehicleInfo.models import VehicleBasic, VehicleModule


class VehicleModuleSerializer(CustomModelSerializer):
    class Meta:
        model = VehicleModule
        fields = ["id", "module_name", "module_param", "param_value"]
        read_only_fields = ["id"]


class VehicleBasicSerializer(CustomModelSerializer):
    modules = VehicleModuleSerializer(many=True, read_only=True)

    class Meta:
        model = VehicleBasic
        fields = "__all__"


class VehicleBasicCreateUpdateSerializer(CustomModelSerializer):
    modules = VehicleModuleSerializer(many=True, required=False)

    class Meta:
        model = VehicleBasic
        fields = [
            "id",
            "product_type",
            "platform",
            "model_type",
            "dispatch_number",
            "dimension",
            "weight",
            "axle_load",
            "wheel_load",
            "center",
            "description",
            "modules",
        ]

    def create(self, validated_data: Dict[str, Any]) -> VehicleBasic:
        modules_data: List[Dict[str, Any]] = validated_data.pop("modules", [])
        instance = VehicleBasic.objects.create(**validated_data)
        self._save_modules(instance, modules_data)
        return instance

    def update(self, instance: VehicleBasic, validated_data: Dict[str, Any]) -> VehicleBasic:
        modules_data = validated_data.pop("modules", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if modules_data is not None:
            # 更新主表时，按提交结果全量覆盖子表
            instance.modules.all().delete()
            self._save_modules(instance, modules_data)
        return instance

    @staticmethod
    def _save_modules(instance: VehicleBasic, modules_data: List[Dict[str, Any]]) -> None:
        objs = [VehicleModule(basic_info=instance, **item) for item in modules_data]
        if objs:
            VehicleModule.objects.bulk_create(objs)
