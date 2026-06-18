from __future__ import annotations

import math

_EARTH_RADIUS_MILES = 3_958.8


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return 2 * _EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def decode_route_geometry(geometry: dict) -> list[tuple[float, float]]:
    """GeoJSON uses [lon, lat] order; we normalise to (lat, lon) throughout."""
    return [(lat, lon) for lon, lat in geometry.get("coordinates", [])]


def cumulative_distances(route_points: list[tuple[float, float]]) -> list[float]:
    distances = [0.0]
    for i in range(1, len(route_points)):
        prev, curr = route_points[i - 1], route_points[i]
        distances.append(distances[-1] + haversine(prev[0], prev[1], curr[0], curr[1]))
    return distances


def route_bounding_box(
    route_points: list[tuple[float, float]],
    margin_miles: float,
) -> tuple[float, float, float, float]:
    """Returns (min_lat, max_lat, min_lon, max_lon) expanded by margin_miles."""
    lats = [p[0] for p in route_points]
    lons = [p[1] for p in route_points]
    deg_margin = margin_miles / 69.0
    return (
        min(lats) - deg_margin,
        max(lats) + deg_margin,
        min(lons) - deg_margin,
        max(lons) + deg_margin,
    )


def nearest_route_index(
    lat: float,
    lon: float,
    route_points: list[tuple[float, float]],
) -> int:
    """Two-pass coarse+fine search.

    A full O(n) scan per station yields O(n²) total across all corridor stations,
    which is prohibitive for long routes. This reduces cost to O(n/20 + 40) per
    station while maintaining sub-mile accuracy for our 50-mile corridor threshold.
    """
    COARSE_STEP = 20
    WINDOW = 20

    best_idx, best_dist = 0, float("inf")
    for i in range(0, len(route_points), COARSE_STEP):
        d = haversine(lat, lon, route_points[i][0], route_points[i][1])
        if d < best_dist:
            best_dist, best_idx = d, i

    for i in range(max(0, best_idx - WINDOW), min(len(route_points), best_idx + WINDOW + 1)):
        d = haversine(lat, lon, route_points[i][0], route_points[i][1])
        if d < best_dist:
            best_dist, best_idx = d, i

    return best_idx


def min_distance_to_route(
    lat: float,
    lon: float,
    route_points: list[tuple[float, float]],
) -> float:
    """Minimum haversine distance from a point to any route point.

    Uses the same coarse+fine approach as nearest_route_index to avoid O(n) per call.
    Accurate enough for the 50-mile corridor pre-filter; not a true perpendicular distance.
    """
    idx = nearest_route_index(lat, lon, route_points)
    return haversine(lat, lon, route_points[idx][0], route_points[idx][1])
