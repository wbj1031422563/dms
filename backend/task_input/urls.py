from django.urls import include, path

urlpatterns = [
    path("", include("task_input.modules.productBasic.urls")),
    path("", include("task_input.modules.vehicleInfo.urls")),
]