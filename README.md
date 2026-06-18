# Route & Fuel Optimization API

A Django REST API that computes the optimal fuel stops between two US locations, minimizing total fuel cost given real truck-stop prices.

---

## Architecture

```
route_planner/
├── services/
│   ├── geocoding.py       # Location resolution with persistent cache
│   ├── routing.py         # OpenRouteService client
│   ├── optimization.py    # Reachable-range greedy fuel stop selector
│   └── route_builder.py   # Orchestrator — public entry point
├── data/
│   └── fuel_import.py     # One-time CSV import utility
├── geometry.py            # Pure geometry functions (no I/O, no Django)
├── exceptions.py          # Domain exception hierarchy
├── models.py              # FuelStation, LocationCache, RouteCache
├── serializers.py         # DRF serializers with full validation
├── views.py               # Thin API views
└── tests/                 # Test package (geometry / optimization / models / api)
```

**External calls per route:**
- First request: 2 Nominatim geocodes (start + end) + 1 ORS Directions call
- Repeated start/end: 0 external calls (DB cache hit)
- Geocoded locations reused: 1 ORS call only

---

## Setup

### Requirements

- Python 3.12+
- A free [OpenRouteService API key](https://openrouteservice.org/dev/#/signup)

### Install

```bash
git clone <repo>
cd django_route
python -m pip install -r requirements.txt
```

### Configure

```bash
copy .env.example .env
# Edit .env — set ORS_API_KEY to your key
```

### Database

```bash
python manage.py migrate
```

### Load Fuel Data

This runs once (or with `--force` to reload). Nominatim geocodes ~500 unique city/state pairs at 1 request/second — expect ~10 minutes on first run.

```bash
python manage.py load_fuel_data
# Re-import from scratch:
python manage.py load_fuel_data --force
```

### Run

```bash
python manage.py runserver
```

---

## API Reference

### `POST /api/route/`

Compute the optimal fuel route between two US locations.

**Request:**
```json
{
  "start": "New York, NY",
  "end": "Los Angeles, CA"
}
```

**Response `200 OK`:**
```json
{
  "start": "New York, NY",
  "end": "Los Angeles, CA",
  "total_distance_miles": 2790.4,
  "total_fuel_gallons": 279.0,
  "total_fuel_cost": 876.23,
  "fuel_stops_count": 5,
  "cached": false,
  "assumptions": {
    "vehicle_range_miles": 500,
    "mpg": 10,
    "starting_fuel": "full_tank",
    "tank_size_gallons": 50
  },
  "fuel_stops": [
    {
      "name": "TA Travel Center",
      "address": "123 Highway Rd",
      "city": "Columbus",
      "state": "OH",
      "retail_price": 3.129,
      "latitude": 39.96,
      "longitude": -82.99,
      "dist_from_start_miles": 487.2,
      "gallons_purchased": 48.72,
      "cost_at_stop": 152.48
    }
  ],
  "route": {
    "type": "FeatureCollection",
    "features": [
      { "type": "Feature", "geometry": { "type": "LineString", "coordinates": [...] }, "properties": {} },
      { "type": "Feature", "geometry": { "type": "Point", "coordinates": [-82.99, 39.96] }, "properties": { "stop_number": 1, ... } }
    ]
  }
}
```

**Error responses:**

| Status | Condition |
|--------|-----------|
| `400` | Missing/invalid fields, same start+end, location name too short |
| `400` | Location not found by geocoder |
| `422` | No fuel stations within 50 miles of this route |
| `503` | OpenRouteService is unavailable |
| `500` | Server misconfiguration (missing ORS key) |

---

### `GET /api/stations/`

Browse loaded fuel stations with optional filters.

**Query params:**

| Param | Type | Example | Description |
|-------|------|---------|-------------|
| `state` | `string` | `TX` | 2-letter state code |
| `min_price` | `float` | `2.50` | Minimum retail price |
| `max_price` | `float` | `4.00` | Maximum retail price |
| `limit` | `int` | `20` | Max results (1–500, default 50) |

**Response `200 OK`:**
```json
{
  "count": 42,
  "stations": [
    {
      "opis_id": 1234,
      "name": "Pilot Flying J",
      "city": "Amarillo",
      "state": "TX",
      "retail_price": 3.089,
      "latitude": 35.22,
      "longitude": -101.83
    }
  ]
}
```

---

### `GET /api/health/`

Returns operational status and data load counts.

```json
{
  "status": "ok",
  "fuel_stations_loaded": 8247,
  "fuel_stations_geocoded": 7891,
  "cached_routes": 12,
  "vehicle_assumptions": { "max_range_miles": 500, "mpg": 10, "starting_fuel": "full_tank" }
}
**Returns:** Total fuel cost, gallons purchased, stop coordinates, and full GeoJSON.
*(Validation: Rejects identical start/end points or invalid cities).*

### 2. Query Fuel Stations
`GET /api/stations/?state=TX&limit=5&max_price=3.50`
**Returns:** Paginated list of stations matching filters.

### 3. System Health
`GET /api/health/`
**Returns:** DB stats, geocoding counts, and cache hits.

---

## 🛠 Architecture Decisions

- **Domain-Driven Design:** Business logic is decoupled from views into `services/` (geocoding, routing, optimization).
- **Graceful Failures:** If ORS goes down, the API returns a clean `503 Service Unavailable`. If no stations exist along a route, it returns `422 Unprocessable Entity` rather than crashing.
- **Data Pruning:** The original OpenRouteService massive raw responses are NOT saved to the DB to prevent storage bloat. Only the final structured GeoJSON is cached.

---

## 💾 Cache Management

### `GET /api/cache/`

List all cached routes with metadata.

### `DELETE /api/cache/delete/`

Invalidate a cached route.

**Request (JSON body or query params):**
```json
{ "start": "New York, NY", "end": "Los Angeles, CA" }
---

## Fuel Stop Algorithm

The vehicle starts with a **full tank (500 miles range, 10 MPG = 50-gallon tank)**.

At each decision point:
1. Compute the farthest reachable point given remaining fuel
2. Find all fuel stations within that range **and** within 50 miles of the route
3. Select the **cheapest** station among candidates (not the nearest)
4. Purchase exactly enough fuel to fill up to a full tank at that station
5. Advance to that station; repeat until destination is within range

This is more cost-effective than fixed-interval checkpoints when price variation exists within the reachable range.

---

## Assumptions

| Assumption | Value | Source |
|-----------|-------|--------|
| Vehicle range (full tank) | 500 miles | Assignment spec |
| Fuel economy | 10 MPG | Assignment spec |
| Starting fuel level | Full tank | Assignment spec |
| Tank capacity | 50 gallons (500 mi ÷ 10 MPG) | Derived |
| Route corridor | 50 miles | Design decision |
| Fuel price per station | Minimum price across all grades | Best-deal assumption |
| Station coordinates | City centroid (Nominatim) | Performance trade-off |
| Coverage | US only (50 states + DC) | Assignment scope |

**Why city-level geocoding?** The dataset has ~8,000 rows but only ~500 unique city/state pairs. Geocoding every row would require ~2 hours at Nominatim's 1 req/s rate limit. City centroids are accurate enough for a 50-mile corridor filter.

---

## Development

### Run tests

```bash
python manage.py test route_planner.tests --verbosity=2
```

### Check system

```bash
python manage.py check
```

---

## Future Improvements

- **Perpendicular corridor distance** — the current filter uses nearest polyline point distance rather than true perpendicular segment distance. Acceptable for 50-mile corridors but could miss stations on curved routes.
- **Geocoding precision** — replace city-centroid geocoding with actual station address geocoding using a batch geocoding API (e.g., Census Geocoder, which is free and accepts bulk addresses).
- **Cache invalidation** — add a `valid_until` timestamp to `RouteCache` so stale fuel prices can be automatically evicted (fuel prices change daily).
- **Rate limiting** — add DRF throttling to prevent API abuse on the `/api/route/` endpoint, which triggers expensive external calls on cache misses.
- **Async geocoding** — run the data import geocoding with `asyncio` + an async-compatible geocoder to reduce the 10-minute load time.
- **PostgreSQL** — switch from SQLite to PostgreSQL for production deployments; enables PostGIS for native geospatial queries.
