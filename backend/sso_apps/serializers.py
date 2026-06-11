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
    class Meta:
        model = SsoAppLink
        fields = "__all__"
