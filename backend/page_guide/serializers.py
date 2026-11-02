from rest_framework import serializers

from dvadmin.utils.serializers import CustomModelSerializer

from page_guide.models import PageGuideStep, PageGuideTour


class PageGuideStepSerializer(CustomModelSerializer):
    class Meta:
        model = PageGuideStep
        fields = ["id", "order", "route", "target", "title", "description", "anchor_text", "anchor_src"]


class PageGuideTourSerializer(CustomModelSerializer):
    steps = PageGuideStepSerializer(many=True, read_only=True)
    steps_count = serializers.SerializerMethodField(read_only=True)

    def get_steps_count(self, obj):
        return obj.steps.count()

    class Meta:
        model = PageGuideTour
        fields = [
            "id", "name", "code", "route", "is_enabled", "sort",
            "steps", "steps_count", "create_datetime", "update_datetime",
        ]


class PageGuideTourCreateUpdateSerializer(CustomModelSerializer):
    class Meta:
        model = PageGuideTour
        fields = ["name", "code", "route", "is_enabled", "sort"]
