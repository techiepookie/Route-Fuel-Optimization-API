from __future__ import annotations

import logging
from dataclasses import dataclass

import requests
from django.conf import settings

from route_planner.exceptions import ConfigurationError, RoutingError
from route_planner.geometry import cumulative_distances, decode_route_geometry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RouteGeometry:
    points: list[tuple[float, float]]
    cumulative_miles: list[float]
    total_miles: float
    geojson_feature: dict


def fetch_route(
    start: tuple[float, float],
    end: tuple[float, float],
) -> RouteGeometry:
    """Fetch driving route from OpenRouteService.

    ORS expects [longitude, latitude] coordinate order per GeoJSON spec.
    We decode the response immediately so callers always work with (lat, lon).

    Raises ConfigurationError if the API key is absent.
    Raises RoutingError on any ORS failure.
    """
    api_key = settings.ORS_API_KEY
    if not api_key:
        raise ConfigurationError(
            "ORS_API_KEY is not configured. "
            "Set it in .env — free key at https://openrouteservice.org/dev/#/signup"
        )

    body = {
        "coordinates": [[start[1], start[0]], [end[1], end[0]]],
        "instructions": False,
        "geometry_simplify": True,
    }

    logger.info("ors_request start=%s end=%s", start, end)
    try:
        response = requests.post(
            f"{settings.ORS_BASE_URL}/v2/directions/driving-car/geojson",
            json=body,
            headers={"Authorization": api_key, "Content-Type": "application/json"},
            timeout=30,
        )
        response.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        raise RoutingError(f"ORS API returned error: {exc.response.text}") from exc
    except requests.exceptions.Timeout as exc:
        raise RoutingError("ORS API request timed out.") from exc
    except requests.exceptions.RequestException as exc:
        raise RoutingError(f"ORS connection failed: {exc}") from exc

    data = response.json()
    features = data.get("features", [])
    if not features:
        raise RoutingError(
            "ORS returned an empty route. Verify that both locations are reachable by road."
        )

    feature = features[0]
    points = decode_route_geometry(feature["geometry"])
    cum_miles = cumulative_distances(points)
    total_miles = cum_miles[-1]

    logger.info("ors_response total_miles=%.1f polyline_points=%d", total_miles, len(points))
    return RouteGeometry(
        points=points,
        cumulative_miles=cum_miles,
        total_miles=total_miles,
        geojson_feature=feature,
    )
