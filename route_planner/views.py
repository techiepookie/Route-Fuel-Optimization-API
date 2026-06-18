from __future__ import annotations

import logging

from django.db.models import Count, Q
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from route_planner.exceptions import (
    ConfigurationError,
    GeocodingError,
    NoStationsError,
    RouteError,
    RoutingError,
)
from route_planner.models import FuelStation, RouteCache
from route_planner.serializers import (
    FuelStationSerializer,
    RouteRequestSerializer,
    RouteResponseSerializer,
    StationQuerySerializer,
)
from route_planner.services.route_builder import build_route

logger = logging.getLogger(__name__)

_EXCEPTION_STATUS_MAP = {
    GeocodingError: status.HTTP_400_BAD_REQUEST,
    RoutingError: status.HTTP_503_SERVICE_UNAVAILABLE,
    NoStationsError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    ConfigurationError: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


class RouteView(APIView):
    def post(self, request: Request) -> Response:
        serializer = RouteRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {"error": "Invalid request", "details": serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = build_route(
                start=serializer.validated_data["start"],
                end=serializer.validated_data["end"],
            )
        except RouteError as exc:
            http_status = _EXCEPTION_STATUS_MAP.get(type(exc), status.HTTP_422_UNPROCESSABLE_ENTITY)
            logger.warning("route_error type=%s message=%s", type(exc).__name__, exc)
            return Response({"error": str(exc)}, status=http_status)
        except Exception:
            logger.exception("unexpected_error_in_route_view")
            return Response(
                {"error": "An unexpected error occurred. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(RouteResponseSerializer(result).data, status=status.HTTP_200_OK)


class StationListView(APIView):
    def get(self, request: Request) -> Response:
        params = StationQuerySerializer(data=request.query_params)
        if not params.is_valid():
            return Response(
                {"error": "Invalid query parameters", "details": params.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated = params.validated_data
        qs = FuelStation.objects.filter(latitude__isnull=False)

        if state := validated.get("state"):
            qs = qs.filter(state=state.upper())
        if min_price := validated.get("min_price"):
            qs = qs.filter(retail_price__gte=min_price)
        if max_price := validated.get("max_price"):
            qs = qs.filter(retail_price__lte=max_price)

        stations = qs.order_by("retail_price")[: validated["limit"]]
        return Response({
            "count": stations.count(),
            "stations": FuelStationSerializer(stations, many=True).data,
        })


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        stats = FuelStation.objects.aggregate(
            total=Count("id"),
            geocoded=Count("id", filter=Q(latitude__isnull=False)),
        )
        return Response({
            "status": "ok",
            "fuel_stations_loaded": stats["total"],
            "fuel_stations_geocoded": stats["geocoded"],
            "cached_routes": RouteCache.objects.count(),
            "vehicle_assumptions": {
                "max_range_miles": 500,
                "mpg": 10,
                "starting_fuel": "full_tank",
            },
        })


class CachedRouteListView(APIView):
    def get(self, request: Request) -> Response:
        routes = RouteCache.objects.order_by("-created_at").values(
            "cache_key", "start_location", "end_location",
            "total_distance_miles", "total_fuel_cost", "hits", "created_at",
        )
        return Response({"cached_routes": list(routes)})


class CachedRouteDetailView(APIView):
    def delete(self, request: Request) -> Response:
        start = (request.data.get("start") or request.query_params.get("start", "")).strip()
        end = (request.data.get("end") or request.query_params.get("end", "")).strip()

        if not start or not end:
            return Response(
                {"error": "Both 'start' and 'end' are required (query params or JSON body)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cache_key = RouteCache.make_key(start, end)
        deleted, _ = RouteCache.objects.filter(cache_key=cache_key).delete()
        if deleted:
            return Response({"deleted": True, "start": start, "end": end})
        return Response({"error": "No cached route found for this start/end pair."}, status=status.HTTP_404_NOT_FOUND)
