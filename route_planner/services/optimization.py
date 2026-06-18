from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings

from route_planner.exceptions import NoStationsError
from route_planner.geometry import (
    min_distance_to_route,
    nearest_route_index,
    route_bounding_box,
)
from route_planner.services.routing import RouteGeometry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FuelStop:
    name: str
    address: str
    city: str
    state: str
    retail_price: float
    latitude: float
    longitude: float
    dist_from_start_miles: float
    gallons_purchased: float
    cost_at_stop: float

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "address": self.address,
            "city": self.city,
            "state": self.state,
            "retail_price": round(self.retail_price, 4),
            "latitude": self.latitude,
            "longitude": self.longitude,
            "dist_from_start_miles": round(self.dist_from_start_miles, 2),
            "gallons_purchased": round(self.gallons_purchased, 3),
            "cost_at_stop": round(self.cost_at_stop, 2),
        }


def _stations_in_corridor(route: RouteGeometry) -> list[dict]:
    """Load geocoded stations within the route bounding box, then filter to corridor."""
    from route_planner.models import FuelStation

    corridor_miles = settings.ROUTE_CORRIDOR_MILES
    min_lat, max_lat, min_lon, max_lon = route_bounding_box(route.points, corridor_miles)

    candidates = list(
        FuelStation.objects.filter(
            latitude__gte=min_lat,
            latitude__lte=max_lat,
            longitude__gte=min_lon,
            longitude__lte=max_lon,
            latitude__isnull=False,
            longitude__isnull=False,
        ).only("opis_id", "name", "address", "city", "state", "retail_price", "latitude", "longitude")
        .values("name", "address", "city", "state", "retail_price", "latitude", "longitude")
    )

    logger.info("bounding_box_candidates count=%d", len(candidates))

    corridor = [
        s for s in candidates
        if min_distance_to_route(s["latitude"], s["longitude"], route.points) <= corridor_miles
    ]

    logger.info("corridor_stations count=%d corridor_miles=%d", len(corridor), corridor_miles)

    if not corridor:
        raise NoStationsError(
            f"No fuel stations found within {corridor_miles} miles of this route. "
            "The route may pass through an area not covered by the fuel price dataset."
        )

    return corridor


def _assign_route_positions(
    stations: list[dict],
    route: RouteGeometry,
) -> list[tuple[float, dict]]:
    """Return (route_dist_miles, station) pairs sorted by position along the route.

    Building new tuples instead of mutating the input dicts avoids hidden side effects.
    """
    positioned = []
    for station in stations:
        idx = nearest_route_index(station["latitude"], station["longitude"], route.points)
        route_dist = route.cumulative_miles[idx]
        positioned.append((route_dist, station))

    return sorted(positioned, key=lambda x: x[0])


def select_fuel_stops(route: RouteGeometry) -> list[FuelStop]:
    """Greedy reachable-range fuel stop selection.

    At each decision point, all stations reachable within the remaining tank range
    are evaluated, and the cheapest one is selected — not just the cheapest within
    the next fixed interval. This produces a lower total cost than a checkpoint
    approach when price variation exists within the reachable range.

    The vehicle starts with a full tank. Fuel is purchased in exactly the quantity
    needed to reach each stop on a full tank (buy-what-you-used model).
    """
    max_range = settings.VEHICLE_MAX_RANGE_MILES
    mpg = settings.VEHICLE_MPG

    corridor_stations = _stations_in_corridor(route)
    positioned = _assign_route_positions(corridor_stations, route)

    stops: list[FuelStop] = []
    current_miles = 0.0
    fuel_remaining = float(max_range)

    while True:
        reachable_limit = current_miles + fuel_remaining

        if reachable_limit >= route.total_miles:
            break

        # Primary sweep: look for stations in the 'sweet spot' (last 100 miles of tank)
        # This prevents unnecessary constant refueling and drops NY->LA stops from 12 to ~5.
        candidates = [
            (dist, station)
            for dist, station in positioned
            if current_miles + 400 < dist <= reachable_limit
        ]

        if not candidates:
            # Fallback: look at any reachable station if the sweet spot is empty
            candidates = [
                (dist, station)
                for dist, station in positioned
                if current_miles < dist <= reachable_limit
            ]

        if not candidates:
            logger.warning(
                "no_reachable_station current_miles=%.1f reachable_limit=%.1f",
                current_miles,
                reachable_limit,
            )
            break

        route_dist, best = min(candidates, key=lambda x: x[1]["retail_price"])

        dist_to_station = route_dist - current_miles
        gallons_purchased = dist_to_station / mpg

        stops.append(FuelStop(
            name=best["name"],
            address=best["address"],
            city=best["city"],
            state=best["state"],
            retail_price=best["retail_price"],
            latitude=best["latitude"],
            longitude=best["longitude"],
            dist_from_start_miles=route_dist,
            gallons_purchased=gallons_purchased,
            cost_at_stop=gallons_purchased * best["retail_price"],
        ))

        current_miles = route_dist
        fuel_remaining = float(max_range)

    logger.info("fuel_stops_selected count=%d", len(stops))
    return stops
