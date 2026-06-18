from __future__ import annotations

import logging

from geopy.exc import GeocoderServiceError, GeocoderTimedOut
from geopy.geocoders import ArcGIS

from route_planner.exceptions import GeocodingError

logger = logging.getLogger(__name__)

# Module-level instance
_geolocator: ArcGIS | None = None


def _get_geolocator() -> ArcGIS:
    global _geolocator
    if _geolocator is None:
        _geolocator = ArcGIS(user_agent="django-route-fuel-optimizer/1.0")
    return _geolocator


def resolve_location(query: str) -> tuple[float, float]:
    """Return (lat, lon) for an arbitrary location string.

    Checks LocationCache before calling geocoder. Cache misses are persisted
    immediately so the same location is never geocoded twice.

    Raises GeocodingError if the location cannot be resolved.
    """
    from route_planner.models import LocationCache

    normalised = query.strip()
    try:
        entry = LocationCache.objects.get(query=normalised)
        logger.info("geocode_cache_hit query=%r", normalised)
        return entry.latitude, entry.longitude
    except LocationCache.DoesNotExist:
        pass

    logger.info("geocoding query=%r", normalised)
    try:
        location = _get_geolocator().geocode(normalised, timeout=10)
    except (GeocoderTimedOut, GeocoderServiceError) as exc:
        raise GeocodingError(
            f"Geocoding service unavailable for {normalised!r}: {exc}"
        ) from exc

    if location is None:
        raise GeocodingError(
            f"Location not found: {normalised!r}. "
            "Try a more specific address such as 'Chicago, IL, USA'."
        )

    LocationCache.objects.get_or_create(
        query=normalised,
        defaults={"latitude": location.latitude, "longitude": location.longitude},
    )
    return location.latitude, location.longitude


def resolve_city(city: str, state: str) -> tuple[float, float] | None:
    """Return (lat, lon) for a city/state pair, or None on failure.

    Used during bulk CSV import where individual failures are acceptable
    (we skip un-geocodable cities rather than aborting the import).
    """
    query = f"{city}, {state}, USA"
    try:
        return resolve_location(query)
    except GeocodingError:
        return None


def bulk_geocode_cities(
    city_states: set[tuple[str, str]],
) -> dict[tuple[str, str], tuple[float, float]]:
    """Geocode all unique (city, state) pairs.

    Bulk-checks LocationCache first so only genuine misses hit the API.
    Uses Photon concurrently to bypass single-threaded latency limits.
    """
    import concurrent.futures
    from route_planner.models import LocationCache

    query_to_city_state = {
        f"{city}, {state}, USA": (city, state) for city, state in city_states
    }
    coords: dict[tuple[str, str], tuple[float, float]] = {}

    cached = LocationCache.objects.filter(query__in=query_to_city_state.keys())
    for entry in cached:
        key = query_to_city_state[entry.query]
        coords[key] = (entry.latitude, entry.longitude)

    misses = [cs for cs in city_states if cs not in coords]
    if not misses:
        logger.info("all_cities_geocode_cached count=%d", len(coords))
        return coords

    logger.info("geocoding_cities_concurrently count=%d", len(misses))
    new_entries: list[LocationCache] = []

    def _geocode_worker(cs: tuple[str, str]) -> tuple[str, str, tuple[float, float] | None]:
        return cs[0], cs[1], resolve_city(cs[0], cs[1])

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        for city, state, result in executor.map(_geocode_worker, misses):
            if result:
                coords[(city, state)] = result
                new_entries.append(
                    LocationCache(query=f"{city}, {state}, USA", latitude=result[0], longitude=result[1])
                )

    if new_entries:
        LocationCache.objects.bulk_create(new_entries, ignore_conflicts=True)
        logger.info("geocoded_cities_cached count=%d", len(new_entries))

    return coords

