from django.urls import path

from .views import HeatmapView, RoutesView

urlpatterns = [
    path("routes/", RoutesView.as_view(), name="routes"),
    path("heatmap/", HeatmapView.as_view(), name="heatmap"),
]
