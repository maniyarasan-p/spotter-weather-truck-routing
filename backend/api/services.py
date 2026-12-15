import math
from datetime import datetime, timezone

import requests

HEADERS = {"User-Agent": "SpotterTruckRoutingAssessment/1.0 (educational project)"}
OSRM_BASE = "https://router.project-osrm.org"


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


def _weather_from_hourly(hourly, arrival_datetime):
    times = hourly.get("time", [])
    if not times:
        raise ValueError("Weather forecast is unavailable for this checkpoint.")
    target = arrival_datetime.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:00")
    index = min(range(len(times)), key=lambda i: abs(
        datetime.fromisoformat(times[i]).replace(tzinfo=timezone.utc) - datetime.fromisoformat(target).replace(tzinfo=timezone.utc)
    ))
    # Open-Meteo precipitation and snowfall are mm and cm per hour respectively.
    rain_mm = (hourly.get("rain") or hourly.get("precipitation") or [0])[index] or 0
    snow_cm = (hourly.get("snowfall") or [0])[index] or 0
    return {
        "wind_mph": float((hourly.get("wind_speed_10m") or [0])[index] or 0),
        "rain_in_per_hour": float(rain_mm) / 25.4,
        "snow_in_per_hour": float(snow_cm) / 2.54,
        "forecast_time_utc": times[index],
    }


def get_weather_batch(coordinates, arrival_datetimes):
    """Fetch forecasts for multiple checkpoints in one request per small batch."""
    results = []
    batch_size = 20
    for start in range(0, len(coordinates), batch_size):
        batch_coordinates = coordinates[start:start + batch_size]
        batch_times = arrival_datetimes[start:start + batch_size]
        latitudes = ",".join(str(point[1]) for point in batch_coordinates)
        longitudes = ",".join(str(point[0]) for point in batch_coordinates)
        response = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitudes,
                "longitude": longitudes,
                "hourly": "precipitation,rain,snowfall,wind_speed_10m",
                "wind_speed_unit": "mph",
                "forecast_days": 3,
                "timezone": "UTC",
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        # Open-Meteo returns an object for one location and a list for multiple locations.
        forecasts = payload if isinstance(payload, list) else [payload]
        if len(forecasts) != len(batch_coordinates):
            raise ValueError("Weather provider returned an unexpected number of checkpoint forecasts.")
        results.extend(
            _weather_from_hourly(forecast.get("hourly", {}), arrival)
            for forecast, arrival in zip(forecasts, batch_times)
        )
    return results


def get_weather(coordinate, arrival_datetime):
    return get_weather_batch([coordinate], [arrival_datetime])[0]
