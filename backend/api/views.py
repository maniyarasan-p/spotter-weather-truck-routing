import math
from datetime import datetime, timedelta, timezone

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .risk import assess_checkpoint, summarize_route, recommend_route
from .services import get_routes, get_weather_batch, sample_route_coordinates


@api_view(["GET"])
def health(request):
    return Response({
        "status": "ok",
        "service": "Spotter Weather-Aware Truck Routing API",
        "message": "Backend is running."
    })


@api_view(["POST"])
def calculate_routes(request):
    origin = str(request.data.get("origin", "")).strip()
    destination = str(request.data.get("destination", "")).strip()
    departure_text = str(request.data.get("departure_datetime", "")).strip()
    try:
        load_weight = float(request.data.get("load_weight_lb", 0))
        interval = float(request.data.get("checkpoint_interval_miles", 25))
    except (TypeError, ValueError):
        return Response({"error": "Load weight and checkpoint interval must be numbers."}, status=400)

    if not origin or not destination or not departure_text:
        return Response({"error": "Origin, destination, and departure date/time are required."}, status=400)
    if len(origin) > 200 or len(destination) > 200:
        return Response({"error": "Please keep each location under 200 characters."}, status=400)
    if origin.casefold() == destination.casefold():
        return Response({"error": "Origin and destination must be different places."}, status=400)
    if not math.isfinite(load_weight) or not math.isfinite(interval):
        return Response({"error": "Load weight and checkpoint interval must be valid finite numbers."}, status=400)
    if load_weight < 0 or interval not in (10, 25, 50):
        return Response({"error": "Load must be non-negative; checkpoint interval must be 10, 25, or 50 miles."}, status=400)

    try:
        departure = datetime.fromisoformat(departure_text.replace("Z", "+00:00"))
        if departure.tzinfo is None:
            departure = departure.replace(tzinfo=timezone.utc)
        departure = departure.astimezone(timezone.utc)

        provider_routes = get_routes(origin, destination)
        route_results = []
        for index, route in enumerate(provider_routes[:3]):
            geometry = route.get("geometry", {}).get("coordinates", [])
            distance_miles = float(route.get("distance", 0)) / 1609.344
            duration_seconds = float(route.get("duration", 0))
            duration_hours = duration_seconds / 3600
            points = sample_route_coordinates(geometry, interval)
            checkpoints = []
            checkpoint_etas = []
            for point in points:
                fraction = min(1.0, point["distance_miles"] / distance_miles) if distance_miles else 0
                checkpoint_etas.append(departure + timedelta(seconds=duration_seconds * fraction))

            # Limit provider usage: fetch forecasts at start, midpoint, and end of each route.
            # Each checkpoint reuses the geographically nearest representative forecast.
            representative_indices = sorted(set([0, len(points) // 2, len(points) - 1])) if points else []
            representative_weather = get_weather_batch(
                [points[i]["coordinate"] for i in representative_indices],
                [checkpoint_etas[i] for i in representative_indices],
            )
            for point, eta in zip(points, checkpoint_etas):
                nearest_position = min(
                    range(len(representative_indices)),
                    key=lambda j: abs(points[representative_indices[j]]["distance_miles"] - point["distance_miles"]),
                )
                weather = representative_weather[nearest_position]
                risk = assess_checkpoint(weather, load_weight)
                checkpoints.append({
                    "distance_miles": point["distance_miles"],
                    "segment_miles": point["segment_miles"],
                    "coordinate": {"latitude": point["coordinate"][1], "longitude": point["coordinate"][0]},
                    "eta_utc": eta.isoformat(),
                    "weather": weather,
                    **risk,
                })

            route_id = f"route-{index + 1}"
            summary = summarize_route(checkpoints, distance_miles, duration_hours)
            route_results.append({
                "route_id": route_id,
                "name": f"Route {index + 1}",
                "distance_miles": round(distance_miles, 1),
                "duration_hours": round(duration_hours, 2),
                "geometry": geometry,
                "checkpoints": checkpoints,
                "summary": summary,
            })

        best_id = recommend_route([
            {"route_id": route["route_id"], **route["summary"]}
            for route in route_results
        ])
        for route in route_results:
            route["recommended"] = route["route_id"] == best_id

        return Response({
            "origin": origin,
            "destination": destination,
            "departure_datetime_utc": departure.isoformat(),
            "load_weight_lb": load_weight,
            "checkpoint_interval_miles": interval,
            "routes": route_results,
            "recommended_route_id": best_id,
            "route_count": len(route_results),
            "notice": "Weather is sampled at up to three representative points per route (start, midpoint, end) to respect public provider limits; each checkpoint uses its nearest sample. The public routing service may return fewer than three alternatives, and forecast data is limited by the provider's available horizon.",
        })
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    except (OverflowError, TypeError):
        return Response({"error": "The trip details contain an invalid number or date. Please check your entries."}, status=400)
    except Exception as exc:
        # Keep provider diagnostics available to the frontend without exposing credentials.
        return Response({
            "error": "Unable to calculate routes right now.",
            "detail": str(exc)[:500],
            "hint": "Check the location, routing and weather provider availability, then retry."
        }, status=502)
