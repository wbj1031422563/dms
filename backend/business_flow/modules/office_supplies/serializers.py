from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework import serializers

from business_flow.modules.office_supplies.dict_category import office_supply_category_label
from business_flow.modules.office_supplies.models import (
    OfficeSupply,
    OfficeSupplyRequisition,
    OfficeSupplyRequisitionLine,
    RequisitionStatus,
)
from business_flow.modules.office_supplies.services import generate_requisition_no
from dvadmin.utils.serializers import CustomModelSerializer

User = get_user_model()


class OfficeSupplySerializer(CustomModelSerializer):
    category_display = serializers.SerializerMethodField(read_only=True)

    def get_category_display(self, obj: OfficeSupply) -> str:
        return office_supply_category_label(obj.category)

    class Meta:
        model = OfficeSupply
        fields = "__all__"
        read_only_fields = ("id", "create_datetime", "update_datetime")
        extra_kwargs = {
            "spec": {"required": False, "allow_blank": True},
            "brand": {"required": False, "allow_blank": True},
        }


class OfficeSupplyExportSerializer(CustomModelSerializer):
    """台账导出：表头与 export_field_label 的 key 一致。"""

    category_display = serializers.SerializerMethodField(read_only=True)

    def get_category_display(self, obj: OfficeSupply) -> str:
        return office_supply_category_label(obj.category)

    class Meta:
        model = OfficeSupply
        fields = (
            "category_display",
            "name",
            "brand",
            "spec",
            "quantity",
            "unit",
            "safety_stock",
            "remark",
        )


class OfficeSupplyImportSerializer(CustomModelSerializer):
    """台账导入（新增/更新）；类别列为中文，由 import_field_dict 映射为字典 value。"""

    class Meta:
        model = OfficeSupply
        fields = (
            "id",
            "category",
            "name",
            "brand",
            "spec",
            "quantity",
            "unit",
            "safety_stock",
            "remark",
        )
        read_only_fields = ("id", "create_datetime", "update_datetime")

    def _blank_to_none(self, value):
        if value is None or value == "":
            return None
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "category" in attrs and attrs["category"] is not None and attrs["category"] != "":
            attrs["category"] = str(attrs["category"]).strip()
        for key in ("brand", "spec", "remark"):
            if key in attrs:
                attrs[key] = self._blank_to_none(attrs.get(key))
        if "safety_stock" in attrs and (
            attrs["safety_stock"] == "" or attrs["safety_stock"] is None
        ):
            attrs["safety_stock"] = None

        category = attrs.get(
            "category", getattr(self.instance, "category", None) if self.instance else None
        )
        name = attrs.get(
            "name", getattr(self.instance, "name", None) if self.instance else None
        )
        brand = attrs.get(
            "brand",
            getattr(self.instance, "brand", None) if self.instance else None,
        )
        spec = attrs.get(
            "spec", getattr(self.instance, "spec", None) if self.instance else None
        )
        if category is None or not name:
            return attrs

        qs = OfficeSupply.objects.filter(
            category=category,
            name=name,
            brand=brand,
            spec=spec,
            is_deleted=False,
        )
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "已存在相同类别、名称、品牌、规格且在用的台账记录，请勿重复导入。"
            )
        return attrs

    def update(self, instance, validated_data):
        if instance.is_deleted:
            raise serializers.ValidationError(
                "该记录已删除，不能通过导入更新，请使用新增模板或恢复记录后再试。"
            )
        return super().update(instance, validated_data)


class OfficeSupplyOptionSerializer(serializers.ModelSerializer):
    """领用单下拉：仅必要字段，供任意登录用户查询。"""

    category_display = serializers.SerializerMethodField(read_only=True)

    def get_category_display(self, obj: OfficeSupply) -> str:
        return office_supply_category_label(obj.category)

    class Meta:
        model = OfficeSupply
        fields = (
            "id",
            "category",
            "category_display",
            "name",
            "brand",
            "spec",
            "quantity",
            "unit",
        )


class OfficeSupplyRequisitionLineSerializer(CustomModelSerializer):
    supply_name = serializers.CharField(source="supply.name", read_only=True)
    category_snapshot_display = serializers.SerializerMethodField(read_only=True)

    def get_category_snapshot_display(self, obj: OfficeSupplyRequisitionLine) -> str:
        return office_supply_category_label(obj.category_snapshot)

    class Meta:
        model = OfficeSupplyRequisitionLine
        fields = "__all__"
        read_only_fields = ("id", "requisition", "create_datetime", "update_datetime")


class OfficeSupplyRequisitionLineWriteSerializer(serializers.ModelSerializer):
    """创建/更新明细：外键 supply + 数量。"""

    supply = serializers.PrimaryKeyRelatedField(
        queryset=OfficeSupply.objects.filter(is_deleted=False)
    )

    class Meta:
        model = OfficeSupplyRequisitionLine
        fields = ("supply", "qty", "remark")


class OfficeSupplyRequisitionListSerializer(CustomModelSerializer):
    applicant_name = serializers.CharField(source="applicant.name", read_only=True)
    dept_name = serializers.CharField(source="dept.name", read_only=True, default=None)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    flow_data_status = serializers.IntegerField(
        source="flow_data.status", read_only=True, allow_null=True
    )

    class Meta:
        model = OfficeSupplyRequisition
        fields = [
            "id",
            "requisition_no",
            "applicant",
            "applicant_name",
            "dept",
            "dept_name",
            "purpose",
            "status",
            "status_display",
            "stock_deducted",
            "deducted_at",
            "flow_data",
            "flow_data_status",
            "creator_name",
            "create_datetime",
            "update_datetime",
        ]


class OfficeSupplyRequisitionDetailSerializer(OfficeSupplyRequisitionListSerializer):
    lines = OfficeSupplyRequisitionLineSerializer(many=True, read_only=True)

    class Meta:
        model = OfficeSupplyRequisition
        fields = OfficeSupplyRequisitionListSerializer.Meta.fields + [
            "lines",
            "description",
        ]


class OfficeSupplyRequisitionCreateUpdateSerializer(CustomModelSerializer):
    lines = OfficeSupplyRequisitionLineWriteSerializer(many=True)
    applicant = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=False,
    )

    class Meta:
        model = OfficeSupplyRequisition
        fields = ["applicant", "dept", "purpose", "description", "lines"]

    def validate_lines(self, value):
        if not value:
            raise serializers.ValidationError("请至少添加一行明细")
        seen = set()
        for row in value:
            sid = row.get("supply")
            if sid is None:
                continue
            pk = getattr(sid, "pk", sid)
            if pk in seen:
                raise serializers.ValidationError("同一申请内不能重复选择同一种耗材")
            seen.add(pk)
        return value

    def create(self, validated_data):
        lines_data = validated_data.pop("lines")
        request = self.context.get("request")
        user = request.user if request else None
        applicant = validated_data.pop("applicant", None) or user
        # 编号由日期+序号组成，多个请求同时新建时可能拿到同一个候选编号。
        # 事务包住头表和明细，并在唯一键冲突时重新取号，避免偶发并发冲突变成 500。
        for attempt in range(3):
            try:
                with transaction.atomic():
                    requisition = OfficeSupplyRequisition(
                        requisition_no=generate_requisition_no(),
                        applicant=applicant,
                        dept=validated_data.get("dept")
                        or (getattr(user, "dept", None) if user else None),
                        purpose=validated_data.get("purpose"),
                        description=validated_data.get("description"),
                        status=RequisitionStatus.DRAFT,
                    )
                    if user:
                        requisition.creator = user
                        requisition.modifier = str(user.id)
                        if getattr(user, "dept_id", None):
                            requisition.dept_belong_id = str(user.dept_id)
                    requisition.save()
                    for row in lines_data:
                        supply = row["supply"]
                        if supply.is_deleted:
                            raise serializers.ValidationError(
                                f"耗材「{supply.name}」已停用或删除"
                            )
                        OfficeSupplyRequisitionLine.objects.create(
                            requisition=requisition,
                            supply=supply,
                            category_snapshot=supply.category,
                            qty=row["qty"],
                            remark=row.get("remark"),
                            creator=user,
                            modifier=str(user.id) if user else None,
                            dept_belong_id=str(user.dept_id)
                            if user and user.dept_id
                            else None,
                        )
                return requisition
            except IntegrityError:
                if attempt == 2:
                    raise
        raise RuntimeError("创建耗材申请失败，请稍后重试")

    def update(self, instance, validated_data):
        if instance.status != RequisitionStatus.DRAFT:
            raise serializers.ValidationError("仅待提交状态可编辑")
        lines_data = validated_data.pop("lines", None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        request = self.context.get("request")
        user = request.user if request else None
        if user:
            instance.modifier = str(user.id)
        instance.save()
        if lines_data is not None:
            instance.lines.all().delete()
            for row in lines_data:
                supply = row["supply"]
                if supply.is_deleted:
                    raise serializers.ValidationError(f"耗材「{supply.name}」已停用或删除")
                OfficeSupplyRequisitionLine.objects.create(
                    requisition=instance,
                    supply=supply,
                    category_snapshot=supply.category,
                    qty=row["qty"],
                    remark=row.get("remark"),
                    creator=user,
                    modifier=str(user.id) if user else None,
                    dept_belong_id=str(user.dept_id) if user and user.dept_id else None,
                )
        return instance
