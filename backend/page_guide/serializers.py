from rest_framework import serializers

from dvadmin.utils.serializers import CustomModelSerializer

from page_guide.models import PageGuideStep, PageGuideTour
from page_guide.contracts import configuration_errors, guide_revision, validate_route


class PageGuideStepSerializer(CustomModelSerializer):
    class Meta:
        model = PageGuideStep
        fields = ["id", "order", "route", "target", "title", "description", "anchor_text", "anchor_src", "follow_target"]


class PageGuideTourSerializer(CustomModelSerializer):
    steps = PageGuideStepSerializer(many=True, read_only=True)
    steps_count = serializers.SerializerMethodField(read_only=True)
    revision = serializers.SerializerMethodField()
    configuration_errors = serializers.SerializerMethodField()

    def get_revision(self, obj):
        return guide_revision(obj)

    def get_configuration_errors(self, obj):
        return configuration_errors(obj)

    def get_steps_count(self, obj):
        return obj.steps.count()

    class Meta:
        model = PageGuideTour
        fields = [
            "id", "name", "code", "route", "is_enabled", "sort",
            "steps", "steps_count", "revision", "configuration_errors", "create_datetime", "update_datetime",
        ]


class PageGuideTourCreateUpdateSerializer(CustomModelSerializer):
    sort = serializers.IntegerField(min_value=1, max_value=9999, required=False)

    def validate_code(self, value):
        others = PageGuideTour.all_objects.filter(code=value)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError("该标识已被使用（含历史记录），请更换标识")
        return value

    def validate_route(self, value):
        return validate_route(value, wildcard=True)

    def validate(self, attrs):
        instance = self.instance
        if instance and instance.is_enabled and any(key in attrs and attrs[key] != getattr(instance, key) for key in ("name", "code", "route", "sort")):
            raise serializers.ValidationError("请先下线引导再修改配置，保存后重新预览并发布")
        if attrs.get("is_enabled") is True:
            if instance is None or configuration_errors(instance):
                raise serializers.ValidationError("请先保存有效步骤，再发布引导")
        return attrs

    class Meta:
        model = PageGuideTour
        fields = ["name", "code", "route", "is_enabled", "sort"]
