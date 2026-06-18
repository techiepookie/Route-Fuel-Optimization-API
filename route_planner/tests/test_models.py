from django.test import TestCase

from route_planner.models import FuelStation, LocationCache, RouteCache


class RouteCacheMakeKeyTest(TestCase):
    def test_deterministic(self):
        self.assertEqual(
            RouteCache.make_key("New York, NY", "Los Angeles, CA"),
            RouteCache.make_key("New York, NY", "Los Angeles, CA"),
        )

    def test_case_insensitive(self):
        self.assertEqual(
            RouteCache.make_key("new york, ny", "los angeles, ca"),
            RouteCache.make_key("NEW YORK, NY", "LOS ANGELES, CA"),
        )

    def test_distinct_routes_produce_distinct_keys(self):
        self.assertNotEqual(
            RouteCache.make_key("New York, NY", "Los Angeles, CA"),
            RouteCache.make_key("Chicago, IL", "Miami, FL"),
        )

    def test_sha256_length(self):
        self.assertEqual(len(RouteCache.make_key("A", "B")), 64)

    def test_reversed_route_is_different_key(self):
        self.assertNotEqual(
            RouteCache.make_key("A", "B"),
            RouteCache.make_key("B", "A"),
        )


class FuelStationStrTest(TestCase):
    def test_str_representation(self):
        s = FuelStation(name="Test Stop", city="Austin", state="TX", retail_price=3.129)
        self.assertIn("Austin", str(s))
        self.assertIn("TX", str(s))


class LocationCacheStrTest(TestCase):
    def test_str_includes_query(self):
        lc = LocationCache(query="Chicago, IL, USA", latitude=41.88, longitude=-87.63)
        self.assertIn("Chicago", str(lc))
