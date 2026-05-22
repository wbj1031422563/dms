from __future__ import annotations

from typing import Any, Dict, List, Optional

from rest_framework import serializers

from dvadmin.utils.serializers import CustomModelSerializer

from task_input.modules.productBasic.models import ProductBasic


class ProductBasicSerializer(CustomModelSerializer):
    """
    通用序列化器（含 children，用于树展示）
    """

    children: serializers.SerializerMethodField = serializers.SerializerMethodField()

    class Meta:
        model = ProductBasic
        fields = "__all__"

    def get_children(self, obj: ProductBasic) -> List[Dict[str, Any]]:
        children = getattr(obj, "_prefetched_children", None)
        if children is None:
            children = list(obj.children.all().order_by("sort_order", "id"))
        return ProductBasicSerializer(children, many=True, context=self.context).data


class ProductBasicCreateUpdateSerializer(CustomModelSerializer):
    """
    创建/更新序列化器
    """

    parent_id = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = ProductBasic
        fields = [
            "id",
            "node_code",
            "node_name",
            "description",
            "parent_id",
            "sort_order",
            "status",
        ]

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        instance: Optional[ProductBasic] = getattr(self, "instance", None)
        node_code = attrs.get("node_code", (instance.node_code if instance else None))
        parent_id = attrs.get("parent_id", None)
        if instance and parent_id is not None:
            if instance.pk and parent_id == instance.pk:
                raise serializers.ValidationError({"parent_id": "父节点不能是自己"})
            if instance.pk and instance.path and parent_id:
                parent = ProductBasic.objects.filter(pk=parent_id).only("id", "path").first()
                if parent and parent.path:
                    if parent.path.startswith(instance.path.rstrip("/") + "/") or parent.path == instance.path:
                        raise serializers.ValidationError({"parent_id": "父节点不能选择自己的子节点"})

        # 父节点禁用时，不允许提交当前节点为启用
        if parent_id is None and instance:
            target_parent_id = instance.parent_id
        else:
            target_parent_id = parent_id

        if "status" in attrs:
            target_status = attrs["status"]
        else:
            target_status = instance.status if instance else ProductBasic.STATUS_ENABLED

        if target_parent_id and target_status == ProductBasic.STATUS_ENABLED:
            parent = ProductBasic.objects.filter(pk=target_parent_id).only("id", "status").first()
            if parent and parent.status == ProductBasic.STATUS_DISABLED:
                raise serializers.ValidationError({"status": "父节点为禁用状态，当前节点不能启用"})

        # 仅对未删除数据做 node_code 唯一约束
        if node_code:
            duplicated_qs = ProductBasic.objects.filter(node_code=node_code)
            if instance and instance.pk:
                duplicated_qs = duplicated_qs.exclude(pk=instance.pk)
            if duplicated_qs.exists():
                raise serializers.ValidationError({"node_code": "节点编码已存在"})
        return attrs

    def create(self, validated_data: Dict[str, Any]) -> ProductBasic:
        parent_id = validated_data.pop("parent_id", None)
        node_code = validated_data.get("node_code")
        deleted_obj = ProductBasic.all_objects.filter(node_code=node_code, is_deleted=True).order_by("-id").first()

        # 命中同编码软删除记录时，直接恢复并更新，避免“删除后无法重建”
        if deleted_obj:
            for k, v in validated_data.items():
                setattr(deleted_obj, k, v)
            deleted_obj.parent_id = parent_id
            deleted_obj.is_deleted = False
            deleted_obj.save()
            return deleted_obj

        obj = ProductBasic(**validated_data)
        obj.parent_id = parent_id
        obj.save()
        return obj

    def update(self, instance: ProductBasic, validated_data: Dict[str, Any]) -> ProductBasic:
        parent_id = validated_data.pop("parent_id", None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if "parent_id" in self.initial_data:
            instance.parent_id = parent_id
        instance.save()
        return instance
