from django.contrib import admin
from route_planner.models import FuelStation, LocationCache, RouteCache


@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = ("opis_id", "name", "city", "state", "retail_price", "latitude", "longitude")
    list_filter = ("state",)
    search_fields = ("name", "city", "opis_id")
    ordering = ("state", "retail_price")
    list_per_page = 50


@admin.register(LocationCache)
class LocationCacheAdmin(admin.ModelAdmin):
    list_display = ("query", "latitude", "longitude", "created_at")
    search_fields = ("query",)
    readonly_fields = ("created_at",)


@admin.register(RouteCache)
class RouteCacheAdmin(admin.ModelAdmin):
    list_display = (
        "start_location", "end_location",
        "total_distance_miles", "total_fuel_cost",
        "stop_count", "hits", "created_at",
    )
    search_fields = ("start_location", "end_location")
    ordering = ("-created_at",)
    readonly_fields = ("cache_key", "created_at", "hits")

    @admin.display(description="# Stops")
    def stop_count(self, obj: RouteCache) -> int:
        return len(obj.stops_data)
