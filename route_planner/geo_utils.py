"""Compatibility shim — geometry module was renamed from geo_utils."""
from route_planner.geometry import (  # noqa: F401
    haversine,
    decode_route_geometry as decode_ors_geometry,
    cumulative_distances,
    route_bounding_box as bounding_box,
    nearest_route_index,
    min_distance_to_route as point_to_route_distance_miles,
)
