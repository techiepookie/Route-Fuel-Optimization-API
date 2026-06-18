from django.urls import path
from route_planner.views import (
    CachedRouteDetailView,
    CachedRouteListView,
    HealthView,
    RouteView,
    StationListView,
)

urlpatterns = [
    path("route/", RouteView.as_view(), name="route"),
    path("stations/", StationListView.as_view(), name="stations"),
    path("health/", HealthView.as_view(), name="health"),
    path("cache/", CachedRouteListView.as_view(), name="cache-list"),
    path("cache/delete/", CachedRouteDetailView.as_view(), name="cache-delete"),
]
