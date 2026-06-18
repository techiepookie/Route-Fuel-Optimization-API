from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from route_planner.exceptions import (
    ConfigurationError,
    GeocodingError,
    NoStationsError,
    RoutingError,
)
from route_planner.models import FuelStation, RouteCache

_MOCK_RESULT = {
    "start": "New York, NY",
    "end": "Los Angeles, CA",
    "total_distance_miles": 2790.0,
    "total_fuel_gallons": 279.0,
    "total_fuel_cost": 876.0,
    "fuel_stops_count": 5,
    "fuel_stops": [],
    "route": {"type": "FeatureCollection", "features": []},
    "cached": False,
    "assumptions": {"vehicle_range_miles": 500, "mpg": 10, "starting_fuel": "full_tank", "tank_size_gallons": 50},
}


class RouteEndpointTest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _post(self, payload):
        return self.client.post("/api/route/", payload, format="json")

    def test_missing_fields_returns_400(self):
        self.assertEqual(self._post({}).status_code, 400)

    def test_same_start_end_returns_400(self):
        self.assertEqual(self._post({"start": "Chicago, IL", "end": "Chicago, IL"}).status_code, 400)

    def test_too_short_location_returns_400(self):
        self.assertEqual(self._post({"start": "A", "end": "Los Angeles, CA"}).status_code, 400)

    @patch("route_planner.views.build_route", return_value=_MOCK_RESULT)
    def test_valid_request_returns_200(self, mock_build):
        resp = self._post({"start": "New York, NY", "end": "Los Angeles, CA"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("fuel_stops", data)
        self.assertIn("route", data)
        self.assertIn("assumptions", data)
        mock_build.assert_called_once_with(start="New York, NY", end="Los Angeles, CA")

    @patch("route_planner.views.build_route", return_value={**_MOCK_RESULT, "cached": True})
    def test_cached_flag_propagates(self, _):
        resp = self._post({"start": "New York, NY", "end": "Los Angeles, CA"})
        self.assertTrue(resp.json()["cached"])

    @patch("route_planner.views.build_route", side_effect=GeocodingError("Location not found"))
    def test_geocoding_error_returns_400(self, _):
        resp = self._post({"start": "Nonexistent Xyz", "end": "Los Angeles, CA"})
        self.assertEqual(resp.status_code, 400)

    @patch("route_planner.views.build_route", side_effect=RoutingError("ORS timed out"))
    def test_routing_error_returns_503(self, _):
        resp = self._post({"start": "New York, NY", "end": "Los Angeles, CA"})
        self.assertEqual(resp.status_code, 503)

    @patch("route_planner.views.build_route", side_effect=NoStationsError("No stations"))
    def test_no_stations_returns_422(self, _):
        resp = self._post({"start": "New York, NY", "end": "Los Angeles, CA"})
        self.assertEqual(resp.status_code, 422)

    @patch("route_planner.views.build_route", side_effect=ConfigurationError("Missing key"))
    def test_configuration_error_returns_500(self, _):
        resp = self._post({"start": "New York, NY", "end": "Los Angeles, CA"})
        self.assertEqual(resp.status_code, 500)


class HealthEndpointTest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_returns_200(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_reflects_station_count(self):
        FuelStation.objects.create(
            opis_id=1, name="Test", address="Rd", city="Austin",
            state="TX", retail_price=3.0, latitude=30.0, longitude=-97.0,
        )
        resp = self.client.get("/api/health/")
        data = resp.json()
        self.assertEqual(data["fuel_stations_loaded"], 1)
        self.assertEqual(data["fuel_stations_geocoded"], 1)


class StationListEndpointTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        FuelStation.objects.bulk_create([
            FuelStation(opis_id=1, name="Cheap TX", address="Rd", city="Austin",
                        state="TX", retail_price=2.80, latitude=30.0, longitude=-97.0),
            FuelStation(opis_id=2, name="Pricey TX", address="Rd", city="Houston",
                        state="TX", retail_price=4.50, latitude=29.7, longitude=-95.3),
            FuelStation(opis_id=3, name="NY Stop", address="Rd", city="Albany",
                        state="NY", retail_price=3.50, latitude=42.6, longitude=-73.7),
        ])

    def _get(self, **params):
        return self.client.get("/api/stations/", params)

    def test_returns_all_geocoded(self):
        self.assertEqual(self._get().json()["count"], 3)

    def test_state_filter(self):
        self.assertEqual(self._get(state="TX").json()["count"], 2)

    def test_max_price_filter(self):
        data = self._get(max_price=3.00).json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["stations"][0]["name"], "Cheap TX")

    def test_ordered_by_price_ascending(self):
        prices = [s["retail_price"] for s in self._get().json()["stations"]]
        self.assertEqual(prices, sorted(prices))

    def test_invalid_state_returns_400(self):
        self.assertEqual(self._get(state="INVALID").status_code, 400)

    def test_invalid_price_returns_400(self):
        self.assertEqual(self._get(max_price="banana").status_code, 400)

    def test_min_greater_than_max_returns_400(self):
        self.assertEqual(self._get(min_price=5.00, max_price=2.00).status_code, 400)


class CacheEndpointTest(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_delete_nonexistent_returns_404(self):
        resp = self.client.delete(
            "/api/cache/delete/",
            {"start": "Nowhere", "end": "Elsewhere"},
            format="json",
        )
        self.assertEqual(resp.status_code, 404)

    def test_delete_missing_params_returns_400(self):
        resp = self.client.delete("/api/cache/delete/")
        self.assertEqual(resp.status_code, 400)
