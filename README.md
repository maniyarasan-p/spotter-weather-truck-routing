# Spotter — Weather-Aware Truck Routing

A React + Django web application prototype that compares driving routes using weather forecasts at route checkpoints.

## Features
- Origin and destination geocoding with OpenStreetMap Nominatim.
- Driving routes and GeoJSON geometry from the public OSRM routing service.
- Weather forecast checkpoints from Open-Meteo.
- Configurable checkpoint intervals: 10, 25, or 50 miles.
- Wind, rain, snow, and truck-load risk classification.
- Route recommendation ordered by severe-risk miles, high-risk miles, average risk, then travel time.
- React dashboard with Leaflet map, risk-coloured checkpoint markers, route cards, and a forecast timeline.

## Project structure
```
backend/
  config/          Django project settings and URLs
  api/              Route API, weather services, risk engine, tests
  requirements.txt
  manage.py
frontend/
  src/              React app and responsive styles
  package.json
render.yaml         Render deployment blueprint
```

## Run locally
Requires Python 3.11+ and Node.js 18+.

### Backend
```bash
cd backend
python -m venv .venv
# Activate the virtual environment, then:
pip install -r requirements.txt
python manage.py runserver
```

The API health check is `http://127.0.0.1:8000/api/health/`.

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
Wind: Low <25 mph; Moderate 25–34; High 35–44; Severe 45–54; No Travel >=55.

Rain: Low <0.10 in/hr; Moderate 0.10–0.25; High 0.25–0.50; Severe 0.50–1.00; No Travel >1.00.

Snow: Low <0.5 in/hr; Moderate 0.5–1.0; High 1.0–2.0; Severe 2.0–3.0; No Travel >3.0.

Load overrides: wind >=55 mph means No Travel for any load; wind 45–54 mph with load >30,000 lb means No Travel; wind 35–44 mph with load >40,000 lb means Severe.

## Important limitations
- Public OSRM routing does not guarantee three alternatives; the API returns only routes actually provided.
- Public geocoding, routing, and weather services have usage policies and rate limits. This prototype makes external API requests at calculation time.
- Weather forecast availability is limited by Open-Meteo's forecast horizon. Long trips may require a forecast outside the provider's available range.
- The displayed route risk is a planning aid, not a guarantee of road conditions or a substitute for official warnings.
- Checkpoint weather is queried separately, so long routes with 10-mile sampling may take time and can hit provider limits.

## Deployment
The root `render.yaml` defines a Django web service and a static frontend service for Render. Review the environment variables and deployment logs after creating the services.

## Tests
Run risk engine unit tests:
```bash
cd backend
python -m unittest api.test_risk
```

## License
Educational assessment prototype.
