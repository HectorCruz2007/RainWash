from django.urls import path

from . import views

app_name = "reportes"

urlpatterns = [
    path("precipitacion/", views.ReportePrecipitacionView.as_view(), name="precipitacion"),
]
