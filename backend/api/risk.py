"""
Weather risk rules for truck route checkpoints.
All weather inputs use mph, inches/hour, and pounds.
"""

RISK_SCORE = {"Low": 1, "Moderate": 2, "High": 3, "Severe": 4, "No Travel": 5}


def classify_wind(mph):
    if mph >= 55:
        return "No Travel"
    if mph >= 45:
        return "Severe"
    if mph >= 35:
        return "High"
    if mph >= 25:
        return "Moderate"
    return "Low"


def classify_rain(inches_per_hour):
    if inches_per_hour > 1.0:
        return "No Travel"
    if inches_per_hour >= 0.5:
        return "Severe"
    if inches_per_hour >= 0.25:
        return "High"
    if inches_per_hour >= 0.10:
        return "Moderate"
    return "Low"


def classify_snow(inches_per_hour):
    if inches_per_hour > 3.0:
        return "No Travel"
    if inches_per_hour >= 2.0:
        return "Severe"
    if inches_per_hour >= 1.0:
        return "High"
    if inches_per_hour >= 0.5:
        return "Moderate"
    return "Low"


def assess_checkpoint(weather, load_weight_lb=0):
    """Return the highest weather/load risk for one checkpoint."""
    wind = float(weather.get("wind_mph", 0) or 0)
    rain = float(weather.get("rain_in_per_hour", 0) or 0)
    snow = float(weather.get("snow_in_per_hour", 0) or 0)

    risks = {
        "wind": classify_wind(wind),
        "rain": classify_rain(rain),
        "snow": classify_snow(snow),
    }

    if wind >= 55:
        risks["load_rule"] = "No Travel"
    elif wind >= 45 and load_weight_lb > 30000:
        risks["load_rule"] = "No Travel"
    elif wind >= 35 and load_weight_lb > 40000:
        risks["load_rule"] = "Severe"

    overall = max(risks.values(), key=lambda level: RISK_SCORE[level])
    return {
        "risk_level": overall,
        "risk_score": RISK_SCORE[overall],
        "hazards": risks,
    }


def summarize_route(checkpoints, distance_miles=0, duration_hours=0):
    """Summarize checkpoint risks, weighting each checkpoint by miles represented."""
    severe_miles = 0.0
    high_miles = 0.0
    weighted_score = 0.0
    weighted_miles = 0.0

    for point in checkpoints:
        miles = max(0.0, float(point.get("segment_miles", 0) or 0))
        level = point.get("risk_level", "Low")
        score = RISK_SCORE.get(level, 1)
        weighted_score += score * miles
        weighted_miles += miles
        if level in ("Severe", "No Travel"):
            severe_miles += miles
        elif level == "High":
            high_miles += miles

    average_risk = weighted_score / weighted_miles if weighted_miles else 1.0
    return {
        "distance_miles": round(float(distance_miles), 1),
        "duration_hours": round(float(duration_hours), 2),
        "severe_miles": round(severe_miles, 1),
        "high_miles": round(high_miles, 1),
        "average_risk_score": round(average_risk, 2),
        "no_travel": any(p.get("risk_level") == "No Travel" for p in checkpoints),
    }


def recommend_route(route_summaries):
    """Choose by severe miles, high miles, average risk, then travel time."""
    if not route_summaries:
        return None
    ranked = sorted(
        route_summaries,
        key=lambda route: (
            route.get("severe_miles", 0),
            route.get("high_miles", 0),
            route.get("average_risk_score", 1),
            route.get("duration_hours", float("inf")),
        ),
    )
    return ranked[0].get("route_id")
