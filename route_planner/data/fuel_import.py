import csv
import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

_US_STATES = frozenset({
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
    "DC",
})


def _load_offline_city_coords() -> dict[tuple[str, str], tuple[float, float]]:
    """Load coordinates from the local us_cities.csv database."""
    coords = {}
    csv_path = settings.BASE_DIR / "us_cities.csv"
    if not csv_path.exists():
        logger.warning("us_cities.csv not found, offline geocoding unavailable.")
        return coords

    with open(csv_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            city = row.get("CITY", "").strip().lower()
            state = row.get("STATE_CODE", "").strip().upper()
            try:
                lat = float(row["LATITUDE"])
                lon = float(row["LONGITUDE"])
                coords[(city, state)] = (lat, lon)
            except (ValueError, KeyError):
                pass
    return coords


def _parse_stations(csv_path: Path) -> dict[int, dict]:
    """Parse CSV into a dict keyed by OPIS ID, keeping the minimum price per station."""
    stations: dict[int, dict] = {}

    with open(csv_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            state = row["State"].strip().upper()
            if state not in _US_STATES:
                continue

            try:
                opis_id = int(row["OPIS Truckstop ID"])
                price = float(row["Retail Price"])
            except (ValueError, KeyError):
                continue

            rack_raw = row.get("Rack ID", "").strip()

            if opis_id in stations:
                if price < stations[opis_id]["retail_price"]:
                    stations[opis_id]["retail_price"] = price
            else:
                stations[opis_id] = {
                    "name": row["Truckstop Name"].strip(),
                    "address": row["Address"].strip(),
                    "city": row["City"].strip(),
                    "state": state,
                    "rack_id": int(rack_raw) if rack_raw.isdigit() else None,
                    "retail_price": price,
                }

    logger.info("csv_parsed unique_us_stations=%d", len(stations))
    return stations


def import_fuel_stations(csv_path: Path) -> int:
    """Parse the OPIS CSV and populate the FuelStation table."""
    from route_planner.models import FuelStation

    existing = FuelStation.objects.count()
    if existing > 0:
        logger.info("fuel_stations_already_loaded count=%d", existing)
        return existing

    if not csv_path.exists():
        raise FileNotFoundError(f"Fuel price CSV not found: {csv_path}")

    raw = _parse_stations(csv_path)
    city_coords = _load_offline_city_coords()

    ungeocoded = 0
    to_create: list[FuelStation] = []
    for opis_id, data in raw.items():
        city_lower = data["city"].lower()
        coords = city_coords.get((city_lower, data["state"]))
        if coords is None:
            ungeocoded += 1

        to_create.append(FuelStation(
            opis_id=opis_id,
            name=data["name"],
            address=data["address"],
            city=data["city"],
            state=data["state"],
            rack_id=data["rack_id"],
            retail_price=data["retail_price"],
            latitude=coords[0] if coords else None,
            longitude=coords[1] if coords else None,
        ))

    FuelStation.objects.bulk_create(to_create, batch_size=500, ignore_conflicts=True)

    total = FuelStation.objects.count()
    logger.info("fuel_stations_imported total=%d ungeocoded=%d", total, ungeocoded)
    return total
