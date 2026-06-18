from unittest.mock import patch

from django.test import TestCase

from route_planner.exceptions import NoStationsError
from route_planner.geometry import cumulative_distances
from route_planner.services.optimization import FuelStop, _assign_route_positions, select_fuel_stops
from route_planner.services.routing import RouteGeometry


def _make_route(miles: float) -> RouteGeometry:
    """North-south route of approximately `miles` length."""
    step_deg = miles / 100 / 69.0
    pts = [(40.0 + i * step_deg, -74.0) for i in range(101)]
    cum = cumulative_distances(pts)
    return RouteGeometry(
        points=pts,
        cumulative_miles=cum,
        total_miles=cum[-1],
        geojson_feature={"type": "Feature", "geometry": {"type": "LineString", "coordinates": []}},
    )


def _make_station(route_dist: float, price: float) -> dict:
    return {
        "name": f"Station@{route_dist}mi",
        "address": "Test Rd",
        "city": "Testville",
        "state": "NY",
        "retail_price": price,
        "latitude": 40.0 + route_dist / 69.0,
        "longitude": -74.01,
    }


class AssignRoutePositionsTest(TestCase):
    def test_does_not_mutate_input(self):
        route = _make_route(600)
        stations = [_make_station(300.0, 3.00)]
        original_keys = set(stations[0].keys())
        _assign_route_positions(stations, route)
        self.assertEqual(set(stations[0].keys()), original_keys)

    def test_sorted_by_route_position(self):
        route = _make_route(600)
        stations = [_make_station(400.0, 3.00), _make_station(200.0, 3.50)]
        positioned = _assign_route_positions(stations, route)
        dists = [d for d, _ in positioned]
        self.assertEqual(dists, sorted(dists))


class FuelStopSelectionTest(TestCase):
    def _run(self, total_miles: float, station_dicts: list[dict]) -> list[FuelStop]:
        route = _make_route(total_miles)
        with patch("route_planner.services.optimization._stations_in_corridor", return_value=station_dicts):
            return select_fuel_stops(route)

    def test_no_stop_required_under_500_miles(self):
        stops = self._run(400, [_make_station(200.0, 3.50)])
        self.assertEqual(stops, [])

    def test_picks_cheapest_reachable_not_nearest(self):
        """Expensive station at 350mi and cheap at 480mi — both reachable.
        Algorithm must pick the cheaper one even though it is farther away.
        """
        stops = self._run(700, [_make_station(350.0, 4.50), _make_station(480.0, 2.80)])
        self.assertEqual(len(stops), 1)
        self.assertAlmostEqual(stops[0].retail_price, 2.80, places=2)

    def test_two_stops_for_1200_mile_route(self):
        stops = self._run(1200, [_make_station(400.0, 3.20), _make_station(800.0, 3.10)])
        self.assertEqual(len(stops), 2)

    def test_cost_calculation(self):
        stops = self._run(700, [_make_station(450.0, 3.00)])
        self.assertEqual(len(stops), 1)
        # 450 miles / 10 MPG = 45 gallons; delta accounts for polyline discretisation
        self.assertAlmostEqual(stops[0].gallons_purchased, 45.0, delta=1.0)
        self.assertAlmostEqual(stops[0].cost_at_stop, 135.0, delta=3.0)

    def test_no_stations_raises_error(self):
        route = _make_route(700)
        with patch("route_planner.services.optimization._stations_in_corridor", side_effect=NoStationsError("no stations")):
            with self.assertRaises(NoStationsError):
                select_fuel_stops(route)


class FuelStopToDictTest(TestCase):
    def test_to_dict_rounds_correctly(self):
        stop = FuelStop(
            name="Test", address="Rd", city="City", state="TX",
            retail_price=3.123456789,
            latitude=30.0, longitude=-97.0,
            dist_from_start_miles=100.123456,
            gallons_purchased=10.123456,
            cost_at_stop=31.381648,
        )
        d = stop.to_dict()
        self.assertEqual(d["retail_price"], round(3.123456789, 4))
        self.assertEqual(d["dist_from_start_miles"], round(100.123456, 2))
        self.assertEqual(d["gallons_purchased"], round(10.123456, 3))
        self.assertEqual(d["cost_at_stop"], round(31.381648, 2))
