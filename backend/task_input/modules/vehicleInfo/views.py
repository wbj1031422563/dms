from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from task_input.modules.vehicleInfo.models import VehicleBasic
from task_input.modules.vehicleInfo.serializers import VehicleBasicCreateUpdateSerializer, VehicleBasicSerializer


class VehicleBasicViewSet(SoftDeleteViewSet):
    """
    车辆信息主从表维护
    """

    queryset = VehicleBasic.objects.all()
    serializer_class = VehicleBasicSerializer
    create_serializer_class = VehicleBasicCreateUpdateSerializer
    update_serializer_class = VehicleBasicCreateUpdateSerializer
    search_fields = ["product_type", "platform", "model_type", "dispatch_number"]
    ordering_fields = ["id", "create_datetime"]