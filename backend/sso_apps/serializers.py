import re
from urllib.parse import urlparse

from rest_framework import serializers

from application import dispatch
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer
from sso_apps.models import SsoAppLink, SsoVerificationRecord


SYSTEM_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
INTERNAL_TARGET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")


def _is_http_url(value):
    parsed = urlparse(str(value or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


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

        system_code = str(attrs.get("system_code", getattr(instance, "system_code", "")) or "").strip()
        if system_code and not SYSTEM_CODE_RE.fullmatch(system_code):
            raise serializers.ValidationError({"system_code": "系统标识只能使用字母开头的字母、数字、下划线、点、冒号或短横线"})
        if system_code:
            duplicate = SsoAppLink.objects.filter(system_code=system_code, is_deleted=False)
            if instance is not None:
                duplicate = duplicate.exclude(id=instance.id)
            if duplicate.exists():
                raise serializers.ValidationError({"system_code": "系统标识已存在，必须保持唯一"})
        attrs["system_code"] = system_code

        for field in ("getticket_url", "health_check_url", "api_base_url", "logout_url"):
            value = str(attrs.get(field, getattr(instance, field, "")) or "").strip()
            if value and not _is_http_url(value):
                raise serializers.ValidationError({field: "地址必须是 http:// 或 https:// URL"})
            attrs[field] = value

        deployment_topology = attrs.get(
            "deployment_topology", getattr(instance, "deployment_topology", "unknown")
        )
        valid_topologies = {item[0] for item in SsoAppLink.DEPLOYMENT_TOPOLOGY_CHOICES}
        if deployment_topology not in valid_topologies:
            raise serializers.ValidationError({"deployment_topology": "部署拓扑选项不合法"})
        user_master_source = attrs.get(
            "user_master_source", getattr(instance, "user_master_source", "dms")
        )
        valid_sources = {item[0] for item in SsoAppLink.USER_MASTER_SOURCE_CHOICES}
        if user_master_source not in valid_sources:
            raise serializers.ValidationError({"user_master_source": "用户主数据来源选项不合法"})

        if instance is not None and "health_check_url" in attrs:
            old_health_url = str(getattr(instance, "health_check_url", "") or "").strip()
            if attrs["health_check_url"] != old_health_url:
                attrs.update({
                    "health_status": "unknown",
                    "last_health_checked_at": None,
                    "last_health_message": "",
                })

        if instance is not None and "api_base_url" in attrs:
            old_api_url = str(getattr(instance, "api_base_url", "") or "").strip()
            if attrs["api_base_url"] != old_api_url:
                attrs.update({
                    "api_status": "unknown",
                    "last_api_checked_at": None,
                    "last_api_message": "",
                })

        access_mode = attrs.get("access_mode", getattr(instance, "access_mode", "link"))
        release_state = attrs.get("release_state", getattr(instance, "release_state", "link"))
        verification_status = attrs.get(
            "verification_status", getattr(instance, "verification_status", "unverified")
        )
        target_id = str(
            attrs.get("iam_target_system_id", getattr(instance, "iam_target_system_id", "")) or ""
        ).strip()
        if access_mode != "link" and not system_code:
            raise serializers.ValidationError({
                "system_code": "IAM、OA 和内部票据接入必须填写稳定且唯一的系统标识",
            })
        if access_mode == "internal" and not target_id.startswith("internal:"):
            raise serializers.ValidationError({
                "iam_target_system_id": "内部票据接入必须填写 internal:<目标系统标识>",
            })
        if access_mode == "internal":
            internal_target = target_id[len("internal:"):].strip()
            if not INTERNAL_TARGET_RE.fullmatch(internal_target):
                raise serializers.ValidationError({
                    "iam_target_system_id": "内部目标标识格式不合法",
                })
        if release_state == "sso" and access_mode == "iam" and not target_id:
            raise serializers.ValidationError({
                "iam_target_system_id": "竹云免密发布前必须填写目标系统 appId",
            })
        if release_state == "sso" and access_mode == "internal" and not target_id:
            raise serializers.ValidationError({
                "iam_target_system_id": "内部票据发布前必须填写目标系统标识",
            })
        if release_state == "sso" and access_mode not in {"iam", "internal"}:
            raise serializers.ValidationError({
                "release_state": "只有 IAM 或内部票据接入方式可以发布为可免密",
            })
        if release_state == "sso" and verification_status != "verified":
            raise serializers.ValidationError({
                "verification_status": "只有真实链路验证通过后才能发布为可免密",
            })
        return attrs

    class Meta:
        model = SsoAppLink
        fields = "__all__"
        read_only_fields = (
            "health_status",
            "last_health_checked_at",
            "last_health_message",
            "api_status",
            "last_api_checked_at",
            "last_api_message",
            "verification_status",
            "last_verified_at",
            "last_verified_by",
        )


class SsoVerificationRecordSerializer(CustomModelSerializer):
    app_name = serializers.CharField(source="app.name", read_only=True)
    system_code = serializers.CharField(source="app.system_code", read_only=True)
    level_label = serializers.CharField(source="get_level_display", read_only=True)
    result_label = serializers.CharField(source="get_result_display", read_only=True)
    environment_label = serializers.CharField(source="get_environment_display", read_only=True)
    protocol_label = serializers.CharField(source="get_protocol_display", read_only=True)

    class Meta:
        model = SsoVerificationRecord
        fields = "__all__"
        read_only_fields = (
            "app_name",
            "system_code",
            "level_label",
            "result_label",
            "environment_label",
            "protocol_label",
            "creator",
            "modifier",
            "dept_belong_id",
            "create_datetime",
            "update_datetime",
        )
