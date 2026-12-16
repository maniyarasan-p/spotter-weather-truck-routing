import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

HEADERS = {"User-Agent": "SpotterTruckRoutingAssessment/1.0 (educational project)"}
GRAPHHOPPER_URL = "https://graphhopper.com/api/1/route"
WEATHERAPI_URL = "https://api.weatherapi.com/v1/forecast.json"


def _parse_provider_json(response, provider_name):
    """Parse provider JSON and return a safe diagnostic if the provider sends HTML or empty data."""
    try:
        return response.json()
    except ValueError:
        content_type = response.headers.get("Content-Type", "unknown")
        preview = " ".join(response.text.split())[:180]
        raise RuntimeError(
            f"{provider_name} returned an invalid or empty response "
            f"(HTTP {response.status_code}, content type: {content_type}). "
            f"Response preview: {preview or '[empty response]'}"
        ) from None


def _geocode_hit_matches_query(place, hit):
    """Reject fuzzy geocoder results that do not meaningfully match the entered place."""
    aliases = {
        "usa": "united states",
        "us": "united states",
        "uk": "united kingdom",
        "england": "united kingdom",
        "bangalore": "bengaluru",
        "bombay": "mumbai",
        "madras": "chennai",
        "calcutta": "kolkata",
    }
    fields = ("name", "city", "state", "country", "countrycode", "district",
              "county", "suburb", "street", "postcode", "osm_value")
    candidate = " ".join(str(hit.get(field, "")) for field in fields).casefold()
    candidate = " ".join(candidate.replace(",", " ").split())
    # Each comma-separated part (for example, city and country) must match.
    parts = [part.strip().casefold() for part in place.split(",") if part.strip()]
    if not parts:
        return False
    for part in parts:
        normalized = aliases.get(part, part)
        tokens = [token for token in normalized.replace("-", " ").split() if len(token) >= 3]
        if not tokens:
            continue
        if not any(token in candidate for token in tokens):
            return False
    return True


def geocode_place(place):
    """Geocode a place with GraphHopper and reject unrelated fuzzy matches."""
    api_key = os.environ.get("GRAPHHOPPER_API_KEY")
    if not api_key:
        raise ValueError("Location and routing service is not configured. Add GRAPHHOPPER_API_KEY in the backend environment.")

    try:
        response = requests.get(
            "https://graphhopper.com/api/1/geocode",
            params={"q": place, "limit": 1, "locale": "en", "key": api_key},
            timeout=15,
        )
    except requests.RequestException:
        raise RuntimeError("Could not connect to the location search service. Please try again later.") from None

    if not response.ok:
        raise RuntimeError(
            f"Location search service request failed (HTTP {response.status_code}). "
            "Check the GraphHopper API key and service quota."
        )

    payload = _parse_provider_json(response, "Location search service")
    if payload.get("message"):
        raise RuntimeError("Location search service could not find this place. Check the spelling and try again.")

    hits = payload.get("hits", [])
    if not hits:
        raise ValueError(f"Could not find location: {place}")

    matching_hits = [hit for hit in hits if _geocode_hit_matches_query(place, hit)]
    if not matching_hits:
        raise ValueError(
            f"Could not verify the location '{place}'. Check the spelling and include the city and country."
        )

    point = matching_hits[0].get("point", {})
    if "lat" not in point or "lng" not in point:
        raise RuntimeError("Location search service returned a result without coordinates.")

    return [float(point["lng"]), float(point["lat"])]


def haversine_miles(a, b):
    lon1, lat1 = map(math.radians, a)
    lon2, lat2 = map(math.radians, b)
    dlon, dlat = lon2 - lon1, lat2 - lat1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def sample_route_coordinates(coordinates, interval_miles):
    if not coordinates:
        return []
    samples = [{"coordinate": coordinates[0], "distance_miles": 0.0, "segment_miles": 0.0}]
    next_distance = float(interval_miles)
    travelled = 0.0
    previous = coordinates[0]
    for coordinate in coordinates[1:]:
        segment = haversine_miles(previous, coordinate)
        while segment > 0 and travelled + segment >= next_distance:
            fraction = (next_distance - travelled) / segment
            point = [
                previous[0] + (coordinate[0] - previous[0]) * fraction,
                previous[1] + (coordinate[1] - previous[1]) * fraction,
            ]
            samples.append({
                "coordinate": point,
                "distance_miles": round(next_distance, 2),
                "segment_miles": float(interval_miles),
            })
            next_distance += float(interval_miles)
        travelled += segment
        previous = coordinate
    if travelled > samples[-1]["distance_miles"]:
        samples.append({
            "coordinate": coordinates[-1],
            "distance_miles": round(travelled, 2),
            "segment_miles": round(travelled - samples[-1]["distance_miles"], 2),
        })
    return samples


def get_routes(origin, destination):
    """Return up to three alternative routes from GraphHopper."""
    api_key = os.environ.get("GRAPHHOPPER_API_KEY")
    if not api_key:
        raise ValueError("Routing service is not configured. Add GRAPHHOPPER_API_KEY in the backend environment.")
    # Geocode both endpoints concurrently to avoid stacking provider latency.
    with ThreadPoolExecutor(max_workers=2) as executor:
        start_future = executor.submit(geocode_place, origin)
        end_future = executor.submit(geocode_place, destination)
        start = start_future.result()
        end = end_future.result()
    params = [
        ("point", f"{start[1]},{start[0]}"),
        ("point", f"{end[1]},{end[0]}"),
        ("profile", "car"),
        ("algorithm", "alternative_route"),
        ("alternative_route.max_paths", "3"),
        # Slightly relax route similarity/length limits to help find a third option.
        ("alternative_route.max_weight_factor", "1.8"),
        ("alternative_route.max_share_factor", "0.8"),
        ("points_encoded", "false"),
        ("instructions", "false"),
        ("key", api_key),
    ]
    try:
        response = requests.get(GRAPHHOPPER_URL, params=params, timeout=30)
    except requests.RequestException:
        raise RuntimeError("Could not connect to the routing service. Please try again later.") from None
    if not response.ok:
        raise RuntimeError(f"Routing service request failed (HTTP {response.status_code}). Check the API key or service quota.")
    payload = _parse_provider_json(response, "Routing service")
    if payload.get("message"):
        raise RuntimeError("Routing service could not calculate this journey. Check the locations and API plan.")
    paths = payload.get("paths", [])
    if not paths:
        raise ValueError("The routing service could not find a drivable route.")
    routes = []
    for path in paths[:3]:
        coordinates = path.get("points", {}).get("coordinates", [])
        if not coordinates:
            continue
        routes.append({
            "geometry": {"coordinates": [[point[0], point[1]] for point in coordinates]},
            "distance": float(path.get("distance", 0)),
            "duration": float(path.get("time", 0)) / 1000,
        })
    if not routes:
        raise ValueError("The routing service returned routes without usable map geometry.")
    return routes

def _weather_from_payload(payload, arrival_datetime):
    hourly_records = [
        hour
        for day in payload.get("forecast", {}).get("forecastday", [])
        for hour in day.get("hour", [])
    ]
    if not hourly_records:
        raise ValueError("Weather forecast is unavailable for this checkpoint.")

    target_epoch = arrival_datetime.astimezone(timezone.utc).timestamp()
    hour = min(hourly_records, key=lambda item: abs(float(item["time_epoch"]) - target_epoch))
    forecast_time = datetime.fromtimestamp(int(hour["time_epoch"]), tz=timezone.utc)

    # WeatherAPI reports precipitation in inches and snowfall in centimetres.
    return {
        "wind_mph": float(hour.get("wind_mph") or 0),
        "rain_in_per_hour": float(hour.get("precip_in") or 0),
        "snow_in_per_hour": float(hour.get("snow_cm") or 0) / 2.54,
        "forecast_time_utc": forecast_time.isoformat(),
    }


def get_weather_batch(coordinates, arrival_datetimes):
    """Fetch representative forecasts concurrently while preserving checkpoint order."""
    api_key = os.environ.get("WEATHERAPI_KEY")
    if not api_key:
        raise ValueError("Weather service is not configured. Add WEATHERAPI_KEY in the backend environment.")

    if len(coordinates) != len(arrival_datetimes):
        raise ValueError("Weather checkpoint coordinates and arrival times do not match.")

    def fetch_one(item):
        coordinate, arrival = item
        try:
            response = requests.get(
                WEATHERAPI_URL,
                params={
                    "key": api_key,
                    "q": f"{coordinate[1]},{coordinate[0]}",
                    "days": 3,
                    "aqi": "no",
                    "alerts": "no",
                },
                timeout=15,
            )
        except requests.RequestException:
            raise RuntimeError("Could not connect to the weather service. Please try again later.") from None

        if not response.ok:
            raise RuntimeError(f"Weather service request failed (HTTP {response.status_code}). Check the API key or service quota.")

        payload = _parse_provider_json(response, "Weather service")
        if payload.get("error"):
            error_code = payload["error"].get("code", "unknown")
            raise RuntimeError(f"Weather service rejected the request (provider code {error_code}). Check the API key and plan limits.")

        return _weather_from_payload(payload, arrival)

    items = list(zip(coordinates, arrival_datetimes))
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=min(3, len(items))) as executor:
        return list(executor.map(fetch_one, items))


def get_weather(coordinate, arrival_datetime):
    return get_weather_batch([coordinate], [arrival_datetime])[0]
