import math
import os
from datetime import datetime, timezone

import requests

HEADERS = {"User-Agent": "SpotterTruckRoutingAssessment/1.0 (educational project)"}
OSRM_BASE = "https://router.project-osrm.org"
WEATHERAPI_URL = "https://api.weatherapi.com/v1/forecast.json"


def geocode_place(place):
    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": place, "format": "jsonv2", "limit": 1},
        headers=HEADERS,
        timeout=20,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        raise ValueError(f"Could not find location: {place}")
    return [float(results[0]["lon"]), float(results[0]["lat"])]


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
    start = geocode_place(origin)
    end = geocode_place(destination)
    url = f"{OSRM_BASE}/route/v1/driving/{start[0]},{start[1]};{end[0]},{end[1]}"
    response = requests.get(
        url,
        params={"overview": "full", "geometries": "geojson", "alternatives": "true", "steps": "false"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError("The routing service could not find a drivable route.")
    return data["routes"]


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
    """Fetch hourly WeatherAPI forecasts for the supplied representative checkpoints."""
    api_key = os.environ.get("WEATHERAPI_KEY")
    if not api_key:
        raise ValueError("Weather service is not configured. Add WEATHERAPI_KEY in the backend environment.")

    if len(coordinates) != len(arrival_datetimes):
        raise ValueError("Weather checkpoint coordinates and arrival times do not match.")

    results = []
    for coordinate, arrival in zip(coordinates, arrival_datetimes):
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
                timeout=25,
            )
        except requests.RequestException:
            raise RuntimeError("Could not connect to the weather service. Please try again later.") from None

        if not response.ok:
            raise RuntimeError(f"Weather service request failed (HTTP {response.status_code}). Check the API key or service quota.")

        payload = response.json()
        if payload.get("error"):
            error_code = payload["error"].get("code", "unknown")
            raise RuntimeError(f"Weather service rejected the request (provider code {error_code}). Check the API key and plan limits.")

        results.append(_weather_from_payload(payload, arrival))

    return results


def get_weather(coordinate, arrival_datetime):
    return get_weather_batch([coordinate], [arrival_datetime])[0]
