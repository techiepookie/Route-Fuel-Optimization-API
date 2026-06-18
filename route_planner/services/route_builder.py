from __future__ import annotations

import logging

from django.conf import settings

from route_planner.models import RouteCache
from route_planner.services.geocoding import resolve_location
from route_planner.services.optimization import FuelStop, select_fuel_stops
from route_planner.services.routing import fetch_route

logger = logging.getLogger(__name__)


def _build_geojson(route_feature: dict, stops: list[FuelStop]) -> dict:
    stop_features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [stop.longitude, stop.latitude],
            },
            "properties": {
                "stop_number": i,
                "name": stop.name,
                "city": stop.city,
                "state": stop.state,
                "retail_price": round(stop.retail_price, 4),
                "dist_from_start_miles": round(stop.dist_from_start_miles, 2),
                "gallons_purchased": round(stop.gallons_purchased, 3),
                "cost_at_stop": round(stop.cost_at_stop, 2),
            },
        }
        for i, stop in enumerate(stops, start=1)
    ]
    return {"type": "FeatureCollection", "features": [route_feature, *stop_features]}


def _serialise_result(entry: RouteCache, *, cached: bool) -> dict:
    return {
        "version": "1.0.0",
        "environment": "development",
        "start": entry.start_location,
        "end": entry.end_location,
        "total_distance_miles": entry.total_distance_miles,
        "total_fuel_gallons": entry.total_fuel_gallons,
        "total_fuel_cost": entry.total_fuel_cost,
        "fuel_stops_count": len(entry.stops_data),
        "fuel_stops": entry.stops_data,
        "route": entry.route_geojson,
        "cached": cached,
        "assumptions": {
            "vehicle_range_miles": settings.VEHICLE_MAX_RANGE_MILES,
            "mpg": settings.VEHICLE_MPG,
            "starting_fuel": "full_tank",
            "tank_size_gallons": settings.VEHICLE_MAX_RANGE_MILES / settings.VEHICLE_MPG,
        },
    }


def build_route(start: str, end: str) -> dict:
    """Orchestrate geocoding → routing → optimisation → caching.

    Returns a serialisable result dict. All domain errors propagate as typed
    exceptions for the view layer to map to appropriate HTTP status codes.
    """
    cache_key = RouteCache.make_key(start, end)

    try:
        entry = RouteCache.objects.get(cache_key=cache_key)
        entry.hits += 1
        entry.save(update_fields=["hits"])
        logger.info("route_cache_hit start=%r end=%r", start, end)
        return _serialise_result(entry, cached=True)
    except RouteCache.DoesNotExist:
        pass

    logger.info("route_cache_miss start=%r end=%r", start, end)

    start_coords = resolve_location(start)
    end_coords = resolve_location(end)
    route = fetch_route(start_coords, end_coords)
    stops = select_fuel_stops(route)

    total_gallons = round(route.total_miles / settings.VEHICLE_MPG, 3)
    total_cost = round(sum(s.cost_at_stop for s in stops), 2)
    stops_data = [s.to_dict() for s in stops]
    route_geojson = _build_geojson(route.geojson_feature, stops)

    entry = RouteCache.objects.create(
        cache_key=cache_key,
        start_location=start.strip(),
        end_location=end.strip(),
        stops_data=stops_data,
        route_geojson=route_geojson,
        total_distance_miles=round(route.total_miles, 2),
        total_fuel_gallons=total_gallons,
        total_fuel_cost=total_cost,
    )

    return _serialise_result(entry, cached=False)
