from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.decorators import action

from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.viewset import CustomModelViewSet


class SoftDeleteViewSet(CustomModelViewSet):
    """
    支持软删除的 ViewSet 基类，继承自 CustomModelViewSet。
    重写了单条删除和批量删除，改为 update(is_deleted=True) 而非物理删除。
    """

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.is_deleted = True
        instance.save()
        return DetailResponse(data=[], msg="删除成功")

    keys = openapi.Schema(
        description="主键列表",
        type=openapi.TYPE_ARRAY,
        items=openapi.Schema(type=openapi.TYPE_STRING),
    )

    @swagger_auto_schema(
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["keys"],
            properties={"keys": keys},
        ),
        operation_summary="批量删除",
    )
    @action(methods=["delete"], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        keys = request.data.get("keys", None)
        if keys:
            self.get_queryset().filter(id__in=keys).update(is_deleted=True)
            return SuccessResponse(data=[], msg="删除成功")
        else:
            return ErrorResponse(msg="未获取到keys字段")
