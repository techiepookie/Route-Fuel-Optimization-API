from __future__ import annotations

from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=255, min_length=3)
    end = serializers.CharField(max_length=255, min_length=3)

    def validate_start(self, value: str) -> str:
        return value.strip()

    def validate_end(self, value: str) -> str:
        return value.strip()

    def validate(self, attrs: dict) -> dict:
        if attrs["start"].lower() == attrs["end"].lower():
            raise serializers.ValidationError("Start and end locations must differ.")
        return attrs


class FuelStopSerializer(serializers.Serializer):
    name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    retail_price = serializers.FloatField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    dist_from_start_miles = serializers.FloatField()
    gallons_purchased = serializers.FloatField()
    cost_at_stop = serializers.FloatField()


class RouteResponseSerializer(serializers.Serializer):
    version = serializers.CharField(default="1.0.0")
    environment = serializers.CharField(default="development")
    start = serializers.CharField()
    end = serializers.CharField()
    total_distance_miles = serializers.FloatField()
    total_fuel_gallons = serializers.FloatField()
    total_fuel_cost = serializers.FloatField()
    fuel_stops_count = serializers.IntegerField()
    fuel_stops = FuelStopSerializer(many=True)
    route = serializers.DictField()
    cached = serializers.BooleanField()
    assumptions = serializers.DictField()


class StationQuerySerializer(serializers.Serializer):
    """Validates query params for GET /api/stations/."""

    state = serializers.RegexField(
        r"^[A-Z]{2}$",
        required=False,
        allow_blank=True,
        error_messages={"invalid": "state must be a 2-letter US state code (e.g. TX)."},
    )
    min_price = serializers.FloatField(required=False, min_value=0.0)
    max_price = serializers.FloatField(required=False, min_value=0.0)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=500, default=50)

    def validate(self, attrs: dict) -> dict:
        min_p = attrs.get("min_price")
        max_p = attrs.get("max_price")
        if min_p is not None and max_p is not None and min_p > max_p:
            raise serializers.ValidationError("min_price must be less than or equal to max_price.")
        return attrs


class FuelStationSerializer(serializers.Serializer):
    opis_id = serializers.IntegerField()
    name = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    retail_price = serializers.FloatField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
