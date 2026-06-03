from dvadmin.utils.serializers import CustomModelSerializer
from sso_apps.models import SsoAppLink


class SsoAppLinkSerializer(CustomModelSerializer):
    class Meta:
        model = SsoAppLink
        fields = "__all__"


class SsoAppLinkCreateUpdateSerializer(CustomModelSerializer):
    class Meta:
        model = SsoAppLink
        fields = "__all__"
