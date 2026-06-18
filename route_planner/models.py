from __future__ import annotations

import hashlib

from django.db import models


class FuelStation(models.Model):
    opis_id = models.IntegerField(db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=2, db_index=True)
    rack_id = models.IntegerField(null=True, blank=True)

    # Minimum price across all fuel grades at this station.
    # FloatField is acceptable here; float64 gives ~15 significant digits,
    # far more precision than fuel prices require.
    retail_price = models.FloatField()

    # City-centroid coordinates — see data/fuel_import.py for geocoding strategy.
    latitude = models.FloatField(null=True, blank=True, db_index=True)
    longitude = models.FloatField(null=True, blank=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["state", "retail_price"]),
            models.Index(fields=["latitude", "longitude"]),
        ]
        verbose_name = "Fuel Station"
        verbose_name_plural = "Fuel Stations"

    def __str__(self) -> str:
        return f"{self.name} — {self.city}, {self.state} (${self.retail_price:.3f})"


class LocationCache(models.Model):
    """Geocoded coordinates for a query string, persisted permanently.

    Covers both user-supplied route endpoints and city/state pairs from the
    CSV import, so Nominatim is never called more than once per location.
    """

    query = models.CharField(max_length=255, unique=True, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Location Cache"
        verbose_name_plural = "Location Cache Entries"

    def __str__(self) -> str:
        return f"{self.query} → ({self.latitude:.4f}, {self.longitude:.4f})"


class RouteCache(models.Model):
    """Fully computed route result, keyed by a hash of normalised (start, end).

    Storing the computed GeoJSON and stops means cache hits require zero external
    calls and zero recomputation — response time is purely DB round-trip latency.
    """

    cache_key = models.CharField(max_length=64, unique=True, db_index=True)
    start_location = models.CharField(max_length=255)
    end_location = models.CharField(max_length=255)

    stops_data = models.JSONField()
    route_geojson = models.JSONField()
    total_distance_miles = models.FloatField()
    total_fuel_gallons = models.FloatField()
    total_fuel_cost = models.FloatField()

    created_at = models.DateTimeField(auto_now_add=True)
    hits = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Route Cache"
        verbose_name_plural = "Route Cache Entries"

    def __str__(self) -> str:
        return f"{self.start_location} → {self.end_location} (${self.total_fuel_cost:.2f})"

    @staticmethod
    def make_key(start: str, end: str) -> str:
        normalized = f"{start.strip().lower()}|{end.strip().lower()}"
        return hashlib.sha256(normalized.encode()).hexdigest()
