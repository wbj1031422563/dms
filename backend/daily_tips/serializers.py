# -*- coding: utf-8 -*-

import re



from django.conf import settings

from rest_framework import serializers



from application import dispatch

from daily_tips.models import DailyTip, DailyTipAttachment, DailyTipCategory, DutySchedule

from daily_tips.services import build_attachment_display_url, normalize_mime_type

from daily_tips.validators import validate_highlights, validate_tip_business_rules

from dvadmin.utils.serializers import CustomModelSerializer





def _rewrite_minio_urls_in_html(html: str) -> str:

    if not html:

        return html

    bucket = settings.MINIO_BUCKET

    current_base = f"{settings.MINIO_URL.rstrip('/')}/{bucket}/"

    pattern = re.compile(r'https?://[^/\s"\']+/' + re.escape(bucket) + r'/')

    return pattern.sub(current_base, html)





class DailyTipCategorySerializer(CustomModelSerializer):

    class Meta:

        model = DailyTipCategory

        fields = [

            "id",

            "name",

            "code",

            "color",

            "icon",

            "sort",

            "is_active",

            "create_datetime",

            "update_datetime",

        ]

        read_only_fields = ["id", "create_datetime", "update_datetime"]





class DutyScheduleSerializer(CustomModelSerializer):
    """领导值班排班序列化器"""

    # 覆盖模型层的 CharField(choices=...) 为普通 CharField，允许前端输入自定义值班类型
    duty_type = serializers.CharField(max_length=32, required=False, default="leader")
    time_slot = serializers.CharField(max_length=32, required=False, default="all_day")

    duty_type_label = serializers.SerializerMethodField(read_only=True)
    time_slot_label = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = DutySchedule
        fields = "__all__"
        read_only_fields = ["id"]

    def get_duty_type_label(self, obj):
        return obj.get_duty_type_display() if obj.duty_type in dict(DutySchedule.DUTY_TYPE_CHOICES) else obj.duty_type

    def get_time_slot_label(self, obj):
        return obj.get_time_slot_display() if obj.time_slot in dict(DutySchedule.TIME_SLOT_CHOICES) else obj.time_slot


class DutyScheduleCalendarSerializer(serializers.Serializer):
    """日历视图聚合返回 — 按日期分组"""
    date = serializers.DateField()
    day_of_week = serializers.CharField()  # 周一/周二...
    schedules = DutyScheduleSerializer(many=True)


class DailyTipAttachmentSerializer(CustomModelSerializer):

    """file_url 为存储键；display_url 为浏览器可访问地址。"""



    display_url = serializers.SerializerMethodField()

    preview_url = serializers.SerializerMethodField()



    class Meta:

        model = DailyTipAttachment

        fields = [

            "id",

            "file_name",

            "file_url",

            "display_url",

            "file_size",

            "mime_type",

            "sort",

            "preview_url",

        ]

        read_only_fields = ["id", "file_size", "display_url", "preview_url"]



    def get_display_url(self, obj):

        return build_attachment_display_url(obj.file_url)



    def get_preview_url(self, obj):

        from daily_tips.services import build_attachment_preview_url



        request = self.context.get("request")

        if not request:

            return ""

        try:

            return build_attachment_preview_url(obj)

        except Exception:

            return self.get_display_url(obj)





class DailyTipHomeSerializer(CustomModelSerializer):

    category_name = serializers.CharField(source="category.name", read_only=True)

    category_code = serializers.CharField(source="category.code", read_only=True)

    category_color = serializers.CharField(source="category.color", read_only=True)

    class Meta:

        model = DailyTip

        fields = [

            "id",

            "title",

            "category_name",

            "category_code",

            "category_color",

            "summary",

            "is_pinned",

            "importance",

            "scope_type",

        ]

        read_only_fields = fields


class DailyTipListSerializer(CustomModelSerializer):

    category_name = serializers.CharField(source="category.name", read_only=True)

    category_code = serializers.CharField(source="category.code", read_only=True)

    category_color = serializers.CharField(source="category.color", read_only=True)

    publish_start = serializers.DateField(format="%Y-%m-%d", read_only=True, allow_null=True)

    publish_end = serializers.DateField(format="%Y-%m-%d", read_only=True, allow_null=True)



    class Meta:

        model = DailyTip

        fields = [

            "id",

            "title",

            "category",

            "category_name",

            "category_code",

            "category_color",

            "summary",

            "importance",

            "status",

            "weight",

            "is_pinned",

            "show_on_home",

            "publish_start",

            "publish_end",

            "scope_type",

            "target_user",

            "target_dept",

            "target_role",

            "create_datetime",

            "update_datetime",

        ]

        read_only_fields = fields





class DailyTipDetailSerializer(CustomModelSerializer):

    attachments = DailyTipAttachmentSerializer(many=True, read_only=True)

    category_name = serializers.CharField(source="category.name", read_only=True)

    category_code = serializers.CharField(source="category.code", read_only=True)

    category_color = serializers.CharField(source="category.color", read_only=True)

    content = serializers.SerializerMethodField()

    publish_start = serializers.DateField(format="%Y-%m-%d", read_only=True, allow_null=True)

    publish_end = serializers.DateField(format="%Y-%m-%d", read_only=True, allow_null=True)



    class Meta:

        model = DailyTip

        fields = [

            "id",

            "title",

            "category",

            "category_name",

            "category_code",

            "category_color",

            "summary",

            "content",

            "highlights",

            "importance",

            "status",

            "weight",

            "is_pinned",

            "show_on_home",

            "publish_start",

            "publish_end",

            "scope_type",

            "target_user",

            "target_dept",

            "target_role",

            "attachments",

            "creator_name",

            "create_datetime",

            "update_datetime",

            "description",

        ]

        read_only_fields = fields



    def get_content(self, obj):

        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

        if engine == "minio":

            return _rewrite_minio_urls_in_html(obj.content)

        return obj.content


class DailyTipWriteSerializer(CustomModelSerializer):

    attachments = serializers.ListField(

        child=serializers.DictField(), required=False, allow_empty=True, write_only=True

    )



    class Meta:

        model = DailyTip

        fields = [

            "id",

            "title",

            "category",

            "summary",

            "content",

            "highlights",

            "importance",

            "weight",

            "is_pinned",

            "show_on_home",

            "publish_start",

            "publish_end",

            "scope_type",

            "target_user",

            "target_dept",

            "target_role",

            "description",

            "attachments",

        ]

        read_only_fields = [

            "id",

            "status",

            "creator",

            "modifier",

            "create_datetime",

            "update_datetime",

            "is_deleted",

        ]



    def validate_highlights(self, value):

        return validate_highlights(value)



    def validate(self, attrs):

        validate_tip_business_rules(attrs, self.instance)

        scope = attrs.get(
            "scope_type",
            getattr(self.instance, "scope_type", 0) if self.instance else 0,
        )

        if scope not in (0, 1, 2, 3):
            raise serializers.ValidationError({"scope_type": "无效的接收范围类型"})

        # 部分更新时若未传目标字段，回退到实例当前值
        target_user = attrs.get("target_user")
        if target_user is None and self.instance:
            target_user = list(self.instance.target_user.all())
        target_dept = attrs.get("target_dept")
        if target_dept is None and self.instance:
            target_dept = list(self.instance.target_dept.all())

        if scope == 0:
            attrs["target_user"] = []
            attrs["target_dept"] = []
            attrs["target_role"] = []
        elif scope == 1:
            attrs["target_dept"] = []
            attrs["target_role"] = []
            if not target_user:
                raise serializers.ValidationError({"target_user": "指定用户模式下至少选择一个目标用户"})
        elif scope == 2:
            attrs["target_user"] = []
            attrs["target_role"] = []
            if not target_dept:
                raise serializers.ValidationError({"target_dept": "按部门模式下至少选择一个目标部门"})
        elif scope == 3:
            attrs["target_role"] = []
            if not target_user and not target_dept:
                raise serializers.ValidationError({"target_user": "指定用户+部门模式下至少选择一个目标用户或部门"})

        return attrs

    def _sync_attachments(self, tip, attachments_data):

        if attachments_data is None:

            return

        user = self.context["request"].user

        modifier = str(user.id)

        dept = str(getattr(user, "dept_id", "") or "")

        existing_ids = set(

            tip.attachments.filter(is_deleted=False).values_list("id", flat=True)

        )

        keep_ids = set()

        for idx, item in enumerate(attachments_data or []):

            att_id = item.get("id")

            file_url = (item.get("file_url") or "").strip()

            if not file_url:

                continue

            file_name = (item.get("file_name") or "file").strip()[:255]

            sort_val = item.get("sort", idx)

            mime_type = normalize_mime_type(item.get("mime_type") or "")

            if att_id and att_id in existing_ids:

                DailyTipAttachment.objects.filter(id=att_id, tip=tip).update(

                    file_name=file_name,

                    file_url=file_url,

                    sort=sort_val,

                    mime_type=mime_type,

                    modifier=modifier,

                    dept_belong_id=dept,

                )

                keep_ids.add(att_id)

            else:

                att = DailyTipAttachment.objects.create(

                    tip=tip,

                    file_name=file_name,

                    file_url=file_url,

                    file_size=item.get("file_size"),

                    mime_type=mime_type,

                    sort=sort_val,

                    creator=user,

                    modifier=modifier,

                    dept_belong_id=dept,

                )

                keep_ids.add(att.id)

        remove_ids = existing_ids - keep_ids

        if remove_ids:

            from daily_tips.services import (

                delete_daily_tip_minio_objects,

            )



            urls = []

            for aid in remove_ids:

                att = DailyTipAttachment.objects.filter(id=aid, tip=tip).first()

                if att and att.file_url:

                    urls.append(att.file_url)

            DailyTipAttachment.objects.filter(id__in=remove_ids, tip=tip).update(

                is_deleted=True, modifier=modifier, dept_belong_id=dept

            )

            delete_daily_tip_minio_objects(urls)



    def create(self, validated_data):

        attachments_data = validated_data.pop("attachments", None)

        instance = super().create(validated_data)

        self._sync_attachments(instance, attachments_data)

        return instance



    def update(self, instance, validated_data):

        attachments_data = validated_data.pop("attachments", None)

        instance = super().update(instance, validated_data)

        self._sync_attachments(instance, attachments_data)

        return instance


