# This module is superseded by the services/ package.
# Public entry point: route_planner.services.route_builder.build_route()
from route_planner.services.route_builder import build_route  # noqa: F401

# Internal helpers re-exported for any code that imported them directly
from route_planner.services.optimization import select_fuel_stops as _find_optimal_stops  # noqa: F401
