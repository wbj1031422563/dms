"""统一认证能力清单接口。"""

from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse

from .configuration import build_auth_config


class AuthConfigView(APIView):
    """匿名读取低敏认证能力，不调用 IAM/OA，不返回敏感配置。"""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        return DetailResponse(data=build_auth_config())
