from django.test import SimpleTestCase

from route_planner.geometry import (
    cumulative_distances,
    decode_route_geometry,
    haversine,
    min_distance_to_route,
    nearest_route_index,
    route_bounding_box,
)


class HaversineTest(SimpleTestCase):
    def test_same_point(self):
        self.assertAlmostEqual(haversine(40.0, -74.0, 40.0, -74.0), 0.0, places=5)

    def test_nyc_to_la(self):
        dist = haversine(40.7128, -74.0060, 34.0522, -118.2437)
        self.assertGreater(dist, 2_400)
        self.assertLess(dist, 2_500)

    def test_symmetry(self):
        self.assertAlmostEqual(
            haversine(40.0, -74.0, 35.0, -90.0),
            haversine(35.0, -90.0, 40.0, -74.0),
            places=5,
        )

    def test_one_mile(self):
        dist = haversine(40.0, -74.0, 40.0145, -74.0)
        self.assertAlmostEqual(dist, 1.0, delta=0.05)


class CumulativeDistancesTest(SimpleTestCase):
    def test_single_point_returns_zero(self):
        self.assertEqual(cumulative_distances([(40.0, -74.0)]), [0.0])

    def test_monotonically_increasing(self):
        pts = [(40.0, -74.0), (41.0, -74.0), (42.0, -74.0)]
        dists = cumulative_distances(pts)
        self.assertTrue(all(dists[i] < dists[i + 1] for i in range(len(dists) - 1)))

    def test_total_equals_haversine(self):
        pts = [(40.0, -74.0), (41.0, -74.0)]
        self.assertAlmostEqual(
            cumulative_distances(pts)[-1],
            haversine(40.0, -74.0, 41.0, -74.0),
            places=5,
        )


class DecodeRouteGeometryTest(SimpleTestCase):
    def test_swaps_lon_lat(self):
        geom = {"type": "LineString", "coordinates": [[-74.0060, 40.7128], [-118.2437, 34.0522]]}
        pts = decode_route_geometry(geom)
        self.assertEqual(pts[0], (40.7128, -74.0060))
        self.assertEqual(pts[1], (34.0522, -118.2437))

    def test_empty_geometry(self):
        self.assertEqual(decode_route_geometry({"coordinates": []}), [])


class RouteBoundingBoxTest(SimpleTestCase):
    def test_expands_by_margin(self):
        pts = [(40.0, -74.0), (41.0, -73.0)]
        min_lat, max_lat, min_lon, max_lon = route_bounding_box(pts, margin_miles=69.0)
        self.assertAlmostEqual(min_lat, 39.0, delta=0.05)
        self.assertAlmostEqual(max_lat, 42.0, delta=0.05)


class NearestRouteIndexTest(SimpleTestCase):
    def test_finds_closest(self):
        pts = [(40.0, -74.0), (41.0, -74.0), (42.0, -74.0)]
        self.assertEqual(nearest_route_index(41.0, -74.0, pts), 1)

    def test_coarse_fine_matches_linear(self):
        import math
        step = 0.01
        pts = [(40.0 + i * step, -74.0) for i in range(200)]
        target_lat, target_lon = 41.05, -74.0
        result = nearest_route_index(target_lat, target_lon, pts)
        expected = min(range(len(pts)), key=lambda i: haversine(target_lat, target_lon, pts[i][0], pts[i][1]))
        self.assertEqual(result, expected)


class MinDistanceToRouteTest(SimpleTestCase):
    def test_point_on_route_is_near_zero(self):
        pts = [(40.0, -74.0), (41.0, -74.0), (42.0, -74.0)]
        self.assertLess(min_distance_to_route(41.0, -74.0, pts), 1.0)

    def test_distant_point(self):
        pts = [(40.0, -74.0), (41.0, -74.0)]
        self.assertGreater(min_distance_to_route(40.5, -60.0, pts), 100.0)
