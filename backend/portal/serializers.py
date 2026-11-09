"""门户引擎序列化器（dvadmin CustomModelSerializer 惯例）。"""

from rest_framework import serializers

from dvadmin.utils.serializers import CustomModelSerializer
from portal.models import (
    PortalAuditLog,
    PortalPage,
    PortalUserLayout,
    PortalUserWidget,
    PortalWidgetInstance,
    PortalWidgetType,
)
from portal.validation import (
    validate_data_adapter,
    validate_layout_values,
    validate_widget_config,
    validate_user_widget_config,
)
from portal.schema import validate_schema_definition


class PortalPageSerializer(CustomModelSerializer):
    class Meta:
        model = PortalPage
        fields = "__all__"


class PortalPageCreateUpdateSerializer(CustomModelSerializer):
    class Meta:
        model = PortalPage
        fields = "__all__"


class PortalAuditLogSerializer(CustomModelSerializer):
    page_name = serializers.CharField(source="page.name", read_only=True)
    creator_name = serializers.CharField(source="creator.name", read_only=True)

    class Meta:
        model = PortalAuditLog
        fields = "__all__"


class PortalWidgetTypeSerializer(CustomModelSerializer):
    class Meta:
        model = PortalWidgetType
        fields = "__all__"


class PortalWidgetTypeCreateUpdateSerializer(CustomModelSerializer):
    class Meta:
        model = PortalWidgetType
        fields = "__all__"

    def validate(self, attrs):
        schema = attrs.get("config_schema", getattr(self.instance, "config_schema", {}))
        attrs["config_schema"] = validate_schema_definition(schema)
        return attrs


class PortalWidgetInstanceSerializer(CustomModelSerializer):
    widget_type_name = serializers.CharField(source="widget_type.name", read_only=True)
    page_name = serializers.CharField(source="page.name", read_only=True)

    class Meta:
        model = PortalWidgetInstance
        fields = "__all__"


class PortalWidgetInstanceCreateUpdateSerializer(CustomModelSerializer):
    class Meta:
        model = PortalWidgetInstance
        fields = "__all__"

    def validate(self, attrs):
        widget_type = attrs.get("widget_type") or getattr(self.instance, "widget_type", None)
        if widget_type is not None:
            config = attrs.get("config", getattr(self.instance, "config", {}))
            attrs["config"] = validate_widget_config(widget_type, config)

        data_adapter = attrs.get("data_adapter", getattr(self.instance, "data_adapter", ""))
        attrs["data_adapter"] = validate_data_adapter(data_adapter)

        page = attrs.get("page") or getattr(self.instance, "page", None)
        layout_values = {
            field: attrs.get(field, getattr(self.instance, field, None))
            for field in ("slot", "sort", "x", "y", "w", "h")
        }
        validate_layout_values(layout_values, page=page)
        return attrs


class PortalUserLayoutSerializer(CustomModelSerializer):
    class Meta:
        model = PortalUserLayout
        fields = "__all__"


class PortalUserWidgetSerializer(CustomModelSerializer):
    widget_type_code = serializers.CharField(source="widget_type.code", read_only=True)
    widget_type_name = serializers.CharField(source="widget_type.name", read_only=True)

    class Meta:
        model = PortalUserWidget
        fields = "__all__"


class PortalUserWidgetCreateUpdateSerializer(CustomModelSerializer):
    # user 只能由服务端 perform_create 注入（request.user），客户端传了也不算；
    # 不设 read_only 的话 fields="__all__" 会把 user 当必填，POST 直接被校验拦下
    user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = PortalUserWidget
        fields = "__all__"

    def validate(self, attrs):
        widget_type = attrs.get("widget_type") or getattr(self.instance, "widget_type", None)
        if widget_type is not None:
            if widget_type.status != 1:
                raise serializers.ValidationError({"widget_type": "该组件类型已下架，不能添加"})
            if not widget_type.allow_user_add:
                raise serializers.ValidationError({"widget_type": "该组件类型不允许用户自助添加"})
            # 每用户每类型上限 3 份（防市场刷组件；管理端实例不受此限）
            if self.instance is None:
                request = self.context.get("request")
                user = getattr(request, "user", None)
                if user is not None and user.is_authenticated:
                    count = PortalUserWidget.objects.filter(user=user, widget_type=widget_type).count()
                    if count >= 3:
                        raise serializers.ValidationError({"widget_type": "同类型组件最多添加 3 份"})

            config = attrs.get("config", getattr(self.instance, "config", {}))
            attrs["config"] = validate_user_widget_config(widget_type, config)

        page = PortalPage.objects.filter(code="home", status=1).first()
        layout_values = {
            field: attrs.get(field, getattr(self.instance, field, None))
            for field in ("slot", "sort", "x", "y", "w", "h")
        }
        validate_layout_values(layout_values, page=page)
        return attrs
