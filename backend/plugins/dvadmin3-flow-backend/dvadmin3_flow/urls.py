from rest_framework import routers
from django.urls import re_path
from dvadmin3_flow.views.flow_info import FlowInfoViewSet
from dvadmin3_flow.views.flow_data import FlowDataViewSet

router_url = routers.SimpleRouter()
router_url.register('flow_info', FlowInfoViewSet)
router_url.register('flow_data', FlowDataViewSet)
urlpatterns = [
]
urlpatterns += router_url.urls
