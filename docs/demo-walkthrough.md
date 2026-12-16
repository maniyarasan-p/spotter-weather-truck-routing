# Spotter — 5–7 Minute Demo Walkthrough

Use this as a speaking guide when recording the project walkthrough. Keep the live application visible while explaining each section.

## 0:00–0:40 — Introduction

"Hello, this is Spotter, a weather-aware truck routing application. It helps compare available driving routes using forecast weather conditions along the journey. The goal is to help a dispatcher understand route risks before a truck departs."

Show the application landing page.

## 0:40–1:30 — Trip inputs

Point to the trip form and explain:
- Origin and destination are geocoded using the GraphHopper Geocoding API. The backend checks that the returned result matches the entered place.
- Departure date and time are used to estimate checkpoint arrival times.
- Truck load is entered in pounds and affects wind-risk rules.
- Checkpoint interval can be set to 10, 25, or 50 miles.

Enter a test journey and click **Find weather-aware routes**.

## 1:30–2:30 — Route alternatives

Explain:
"GraphHopper provides the available driving route alternatives. The service may return fewer than three routes depending on the journey, so the application displays the routes actually returned."

Compare route distance, estimated drive time, severe-risk miles, and high-risk miles. Point out the BEST MATCH label and its recommendation explanation.

## 2:30–3:40 — Map and checkpoints

Select each route card. Explain that the map highlights the selected route and shows weather checkpoints along it.

Click a checkpoint marker and describe the popup:
- Risk level
- Distance along the route
- Wind, rain, and snow forecast
- Estimated arrival time

Explain that WeatherAPI provides hourly forecasts. To limit API calls, the backend fetches weather at up to three representative points per route (start, midpoint, and end); each displayed checkpoint reuses the geographically nearest representative sample, matched to the closest forecast hour for that sample's estimated arrival time.

## 3:40–4:40 — Risk engine and load rules

Explain the five risk levels: Low, Moderate, High, Severe, and No Travel.

Mention the important wind rules:
- 55 mph or higher: No Travel for any load.
- 45–54 mph with a load above 30,000 lb: No Travel.
- 35–44 mph with a load above 40,000 lb: Severe.

Explain that the checkpoint risk is the highest risk from wind, rain, snow, and applicable load rules.

## 4:40–5:30 — Recommendation logic

Explain that route ranking follows this order:
1. Fewest severe-risk miles (including No Travel miles).
2. Fewest high-risk miles.
3. Lowest average risk score.
4. Shortest estimated travel time.

Point to the reason displayed under BEST MATCH.

## 5:30–6:20 — Forecast timeline and demo colours

Move the forecast timeline slider and show how checkpoint cards change with the selected time window.

Click **Preview all risk colours**. Explain clearly:
"This is a demonstration mode with simulated weather values to preview all five map colours. These are not live weather conditions and must not be used for an actual trip."

Turn demo mode off to return to the live forecast.

## 6:20–7:00 — Technology and closing

Summarize the architecture:
- React and Vite frontend.
- Django REST API backend.
- GraphHopper for alternative driving routes.
- GraphHopper Geocoding API for geocoding.
- WeatherAPI for hourly forecast data.
- Leaflet for the interactive map.
- Render for hosting.
- GitHub Actions for backend tests and frontend build checks.

Close:
"Spotter brings route alternatives, checkpoint weather, truck-load risk rules, and risk-based route recommendations into one dashboard. Thank you."

## Recording checklist

- Use clear location names with city and country (for example, `Chennai, India`). If a place cannot be verified by the geocoder, Spotter should reject it rather than silently routing to an unrelated match.

- [ ] Open the live application before recording.
- [ ] Use a journey that successfully returns routes.
- [ ] Confirm the route cards and map load.
- [ ] Show at least one checkpoint popup.
- [ ] Show the forecast timeline.
- [ ] Show demo colours and clearly identify them as simulated.
- [ ] Turn demo mode off before finishing.
- [ ] Do not show API keys, environment-variable values, or account credentials.
- [ ] Keep the recording between 5 and 10 minutes.
