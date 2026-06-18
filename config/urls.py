"""
URL configuration for the Route & Fuel Optimization API.
"""
from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse


def api_root(request):
    """API root — lists available endpoints."""
    return JsonResponse(
        {
            "status": "ok",
            "name": "Route & Fuel Optimization API",
            "version": "1.0.0",
            "endpoints": {
                "route": "/api/route/   [POST]",
                "stations": "/api/stations/  [GET]",
                "health": "/api/health/   [GET]",
            },
        }
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("route_planner.urls")),
    path("", api_root),
]
