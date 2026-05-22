from django_filters import rest_framework as filters

from task_input.modules.productBasic.models import ProductBasic


class ProductBasicModelFilter(filters.FilterSet):
    class Meta:
        model = ProductBasic
        fields = {
            "node_code": ["exact", "icontains"],
            "node_name": ["exact", "icontains"],
            "status": ["exact"],
            "parent_id": ["exact"],
        }
