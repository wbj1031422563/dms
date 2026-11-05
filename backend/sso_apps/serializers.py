import re

from rest_framework import serializers

from application import dispatch
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer
from sso_apps.models import SsoAppLink


def _icon_image_display_url(obj) -> str:
    raw = (getattr(obj, "icon_image", None) or "").strip()
    if not raw:
        return ""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if engine == "minio":
        return minio_build_url(raw)
    return raw


class SsoAppLinkSerializer(CustomModelSerializer):
    icon_image = serializers.SerializerMethodField(read_only=True)

    def get_icon_image(self, obj):
        return _icon_image_display_url(obj)

    class Meta:
        model = SsoAppLink
        fields = "__all__"


class SsoAppLinkCreateUpdateSerializer(CustomModelSerializer):
    def validate(self, attrs):
        """把应用目录中的明显配置错误挡在发布前。"""
        instance = getattr(self, "instance", None)
        url = str(attrs.get("url", getattr(instance, "url", "")) or "").strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            raise serializers.ValidationError({"url": "跳转地址必须是 http:// 或 https:// 地址"})

        access_mode = attrs.get("access_mode", getattr(instance, "access_mode", "link"))
        release_state = attrs.get("release_state", getattr(instance, "release_state", "link"))
        verification_status = attrs.get(
            "verification_status", getattr(instance, "verification_status", "unverified")
        )
        target_id = str(
            attrs.get("iam_target_system_id", getattr(instance, "iam_target_system_id", "")) or ""
        ).strip()
        if access_mode == "internal" and not target_id.startswith("internal:"):
            raise serializers.ValidationError({
                "iam_target_system_id": "内部票据接入必须填写 internal:<目标系统标识>",
            })
        if release_state == "sso" and access_mode == "iam" and not target_id:
            raise serializers.ValidationError({
                "iam_target_system_id": "竹云免密发布前必须填写目标系统 appId",
            })
        if release_state == "sso" and access_mode == "internal" and not target_id:
            raise serializers.ValidationError({
                "iam_target_system_id": "内部票据发布前必须填写目标系统标识",
            })
        if release_state == "sso" and verification_status != "verified":
            raise serializers.ValidationError({
                "verification_status": "只有真实链路验证通过后才能发布为可免密",
            })
        return attrs

    class Meta:
        model = SsoAppLink
        fields = "__all__"
