import django_filters

from business_flow.modules.office_supplies.models import OfficeSupply, OfficeSupplyRequisition


class OfficeSupplyFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(field_name="category")
    name = django_filters.CharFilter(field_name="name", lookup_expr="icontains")
    brand = django_filters.CharFilter(field_name="brand", lookup_expr="icontains")

    class Meta:
        model = OfficeSupply
        fields = ("category", "name", "brand")


class OfficeSupplyRequisitionFilter(django_filters.FilterSet):
    """领用单列表筛选（与前端 query 参数对齐）"""

    status = django_filters.NumberFilter(field_name="status")
    create_datetime_start = django_filters.DateTimeFilter(field_name="create_datetime", lookup_expr="gte")
    create_datetime_end = django_filters.DateTimeFilter(field_name="create_datetime", lookup_expr="lte")

    class Meta:
        model = OfficeSupplyRequisition
        fields = ("status", "create_datetime_start", "create_datetime_end")
