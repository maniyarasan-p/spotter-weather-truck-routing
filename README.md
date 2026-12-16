# Spotter — Weather-Aware Truck Routing

Spotter is a React + Django prototype that compares driving routes using forecast weather at checkpoints along each route. It helps a dispatcher review route distance, estimated travel time, weather hazards, truck-load restrictions, and a risk-based recommendation.

## Live application

- Frontend: https://spotter-weather-truck-routing-7vpl.onrender.com
- Backend health check: https://spotter-weather-api-95sm.onrender.com/api/health/

## Features

- Origin and destination geocoding with the GraphHopper Geocoding API, including checks to reject unrelated fuzzy matches.
- Up to three alternative driving routes from GraphHopper (the provider may return fewer).
- Hourly forecasts from WeatherAPI, sampled at up to three representative points (start, midpoint, and end) per route to limit provider requests; each displayed checkpoint uses its nearest representative sample.
- Configurable checkpoint intervals: 10, 25, or 50 miles.
- Estimated arrival time at each checkpoint.
- Wind, rain, snow, and truck-load risk classification.
- Route recommendation ordered by severe-risk miles, high-risk miles, average risk, then travel time.
- Interactive Leaflet map, risk-coloured route segments, checkpoint markers, route comparison cards, and a 0–48 hour forecast timeline.
- A clearly labelled demo mode to preview all five risk colours using simulated weather. Demo values are not live forecasts.

## Technology

- Frontend: React 18, Vite, React Leaflet, Leaflet.
- Backend: Python, Django, Django REST Framework.
- Routing: GraphHopper.
- Geocoding: GraphHopper Geocoding API.
- Weather: WeatherAPI.
- Hosting: Render.
- Automated checks: GitHub Actions (backend unit tests and frontend production build).

## Project structure

```
backend/
  config/          Django project settings and URLs
  api/             Route API, external services, risk engine, tests
  requirements.txt
  manage.py
frontend/
  src/             React app and responsive styles
  package.json
render.yaml        Render deployment blueprint
.github/workflows/ GitHub Actions checks
```

## Required environment variables

Set these on the backend service:

- `GRAPHHOPPER_API_KEY` — API key for alternative route generation.
- `WEATHERAPI_KEY` — API key for hourly weather forecasts.
- `DJANGO_SECRET_KEY` — long, random Django secret.
- `DEBUG=false`
- `ALLOWED_HOSTS` — the deployed backend host (or `*` for a temporary prototype setup).
- `CORS_ALLOW_ALL_ORIGINS=true` — prototype setting; production should restrict this to the frontend origin.

Set this on the frontend build:

- `VITE_API_BASE_URL` — base URL of the deployed Django API, for example `https://your-backend.onrender.com`.

Never commit real API keys or secrets to the repository. Use the hosting provider's environment-variable settings.

## Run locally

Requires Python 3.11+ and Node.js 18+.

### Backend

```bash
cd backend
python -m venv .venv
# Activate the virtual environment, then:
pip install -r requirements.txt
# Set GRAPHHOPPER_API_KEY and WEATHERAPI_KEY in your environment.
python manage.py runserver
```

Health check: `http://127.0.0.1:8000/api/health/`.

### Frontend

In another terminal:

```bash
cd frontend
npm install
# Optional: copy .env.example to .env and set VITE_API_BASE_URL
npm run dev
```

Open the Vite URL shown in the terminal.

## Risk rules

Wind:
- Low: below 25 mph
- Moderate: 25–34 mph
- High: 35–44 mph
- Severe: 45–54 mph
- No Travel: 55 mph or higher

Rain:
- Low: below 0.10 in/hr
- Moderate: 0.10–0.24 in/hr
- High: 0.25–0.49 in/hr
- Severe: 0.50–1.00 in/hr
- No Travel: above 1.00 in/hr

Snow:
- Low: below 0.5 in/hr
- Moderate: 0.5–0.99 in/hr
- High: 1.0–1.99 in/hr
- Severe: 2.0–3.0 in/hr
- No Travel: above 3.0 in/hr

Truck-load overrides:
- Wind at or above 55 mph means No Travel for every load.
- Wind from 45 to below 55 mph with a load above 30,000 lb means No Travel.
- Wind from 35 to below 45 mph with a load above 40,000 lb means Severe.

The overall checkpoint risk is the highest level among wind, rain, snow, and any applicable load rule.

## Route recommendation

Routes are ranked in this order:

1. Fewest severe-risk miles (including No Travel miles).
2. Fewest high-risk miles.
3. Lowest average risk score.
4. Shortest estimated travel time.

The application displays the recommendation reason on the best-match route card. A route provider may return fewer than three alternatives; the application does not invent missing routes.

## Data handling and important limitations

- The location validator checks geocoder result fields against the comma-separated parts of the entered place. Use clear inputs such as `Chennai, India` and `Bengaluru, India`; ambiguous abbreviations or misspellings may be rejected.
- To reduce external API calls and response time, weather is fetched at up to three representative locations per route (start, midpoint, and end). The map and checkpoint list still show the selected route's sampled mile markers, but intermediate markers reuse the nearest representative forecast; they are not independent weather API observations.

## Important limitations

- Forecasts are estimates and may not represent rapidly changing local conditions.
- Public geocoding and external routing/weather services have usage policies, rate limits, and provider-specific coverage.
- Weather forecasts are hourly; the backend requests forecasts at up to three representative locations per route (start, midpoint, and end). Other displayed checkpoints reuse the geographically nearest representative sample. Each representative forecast is matched to the closest available forecast hour for its estimated arrival time.
- Long trips or departures outside the provider's forecast horizon may not have usable forecast data.
- The demo colour preview uses simulated weather only and must not be used for real trip decisions.
- Spotter is a planning prototype, not a substitute for official road closures, weather alerts, or professional dispatch decisions.

## Tests

Backend risk engine tests:

```bash
cd backend
python -m unittest api.test_risk -v
```

Frontend production build:

```bash
cd frontend
npm install
npm run build
```

Both checks also run in GitHub Actions on pushes and pull requests to `main`.

## Assessment walkthrough

For a short demonstration:
1. Enter an origin, destination, departure date/time, load weight, and checkpoint interval.
2. Calculate routes and compare distance, duration, and risk summaries.
3. Select each available route and inspect its map and checkpoint forecast.
4. Move the forecast timeline to inspect later checkpoints.
5. Turn on the demo colour preview and explain that the conditions are simulated.
6. Explain the risk thresholds and route recommendation order.

## License

Educational assessment prototype.
