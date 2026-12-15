import { useEffect, useMemo, useState } from "react";
import { MapContainer, TileLayer, Polyline, CircleMarker, Popup, useMap } from "react-leaflet";

const API_BASE_VALUE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const API_BASE = API_BASE_VALUE.startsWith("http") ? (API_BASE_VALUE.endsWith("/") ? API_BASE_VALUE.slice(0, -1) : API_BASE_VALUE) : `https://${API_BASE_VALUE}`;
const riskColor = { Low: "#22a06b", Moderate: "#d69e2e", High: "#ed8936", Severe: "#e05252", "No Travel": "#8b1e3f" };

function FitRoutes({ routes }) {
  const map = useMap();
  useMemo(() => {
    const coords = routes.flatMap(route => (route.geometry || []).map(([lon, lat]) => [lat, lon]));
    if (coords.length) map.fitBounds(coords, { padding: [30, 30] });
  }, [routes, map]);
  return null;
}

function routeRiskSegments(route) {
  const geometry = route.geometry || [];
  const checkpoints = route.checkpoints || [];
  if (geometry.length < 2) return [];
  const milesBetween = (a, b) => {
    const rad = value => value * Math.PI / 180;
    const dLat = rad(b[1] - a[1]);
    const dLon = rad(b[0] - a[0]);
    const lat1 = rad(a[1]);
    const lat2 = rad(b[1]);
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
    return 3958.8 * 2 * Math.asin(Math.sqrt(h));
  };
  let travelled = 0;
  return geometry.slice(1).map((point, index) => {
    const previous = geometry[index];
    const segmentMiles = milesBetween(previous, point);
    const midpointMiles = travelled + segmentMiles / 2;
    travelled += segmentMiles;
    const nearest = checkpoints.reduce((best, item) =>
      Math.abs(item.distance_miles - midpointMiles) < Math.abs(best.distance_miles - midpointMiles) ? item : best,
      checkpoints[0] || { distance_miles: 0, risk_level: "Low" });
    return {
      positions: [[previous[1], previous[0]], [point[1], point[0]]],
      color: riskColor[nearest.risk_level] || "#22a06b",
      key: index,
    };
  });
}

function MapView({ routes, selectedId }) {
  const selected = routes.find(route => route.route_id === selectedId);
  const center = selected?.geometry?.length
    ? [selected.geometry[0][1], selected.geometry[0][0]]
    : [20.5937, 78.9629];
  return <MapContainer center={center} zoom={6} scrollWheelZoom className="map">
    <TileLayer attribution='&copy; OpenStreetMap contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
    <FitRoutes routes={routes} />
    {routes.filter(route => route.route_id !== selectedId).map(route => <Polyline key={route.route_id}
      positions={(route.geometry || []).map(([lon, lat]) => [lat, lon])}
      pathOptions={{ color: "#94a3b8", weight: 3, opacity: 0.45 }} />)}
    {selected && routeRiskSegments(selected).map(segment => <Polyline key={segment.key}
      positions={segment.positions}
      pathOptions={{ color: segment.color, weight: 6, opacity: 0.9 }} />)}
    {(selected?.checkpoints || []).map((point, i) => <CircleMarker key={i}
      center={[point.coordinate.latitude, point.coordinate.longitude]} radius={7}
      pathOptions={{ color: riskColor[point.risk_level] || "#64748b", fillColor: riskColor[point.risk_level] || "#64748b", fillOpacity: 0.9 }}>
      <Popup><b>{point.risk_level} risk</b><br />Mile {point.distance_miles}<br />Wind: {point.weather.wind_mph.toFixed(1)} mph<br />Rain: {point.weather.rain_in_per_hour.toFixed(2)} in/hr<br />Snow: {point.weather.snow_in_per_hour.toFixed(2)} in/hr<br />ETA: {new Date(point.eta_utc).toLocaleString()}</Popup>
    </CircleMarker>)}
  </MapContainer>;
}

function recommendationReason(route, allRoutes) {
  const others = allRoutes.filter(item => item.route_id !== route.route_id);
  if (!others.length) return "Only route returned by the routing provider.";
  const metrics = [
    { key: "severe_miles", label: "severe-risk miles" },
    { key: "high_miles", label: "high-risk miles" },
    { key: "average_risk_score", label: "average risk score" },
    { key: "duration_hours", label: "estimated drive time" },
  ];
  for (const metric of metrics) {
    const value = Number(route.summary?.[metric.key] ?? 0);
    const bestOther = Math.min(...others.map(item => Number(item.summary?.[metric.key] ?? 0)));
    if (value < bestOther) return `Recommended for the lowest ${metric.label} (${value}).`;
    if (value > bestOther) return `Selected by the overall ranking of severe miles, high-risk miles, average risk, then drive time.`;
  }
  return "Routes are tied on the ranking metrics; this route is the provider's first option.";
}

function addDemoWeather(route) {
  const levels = ["Low", "Moderate", "High", "Severe", "No Travel"];
  const winds = [12, 30, 38, 48, 58];
  const checkpoints = (route.checkpoints || []).map((point, index) => {
    const levelIndex = index % levels.length;
    return {
      ...point,
      risk_level: levels[levelIndex],
      weather: { ...point.weather, wind_mph: winds[levelIndex], rain_in_per_hour: 0, snow_in_per_hour: 0 },
    };
  });
  const countMiles = level => checkpoints.filter(point => point.risk_level === level).length * 10;
  return {
    ...route,
    checkpoints,
    summary: {
      ...route.summary,
      severe_miles: countMiles("Severe"),
      high_miles: countMiles("High"),
      no_travel: checkpoints.some(point => point.risk_level === "No Travel"),
    },
  };
}

export default function App() {
  const [form, setForm] = useState({ origin: "", destination: "", departure_datetime: "", load_weight_lb: "30000", checkpoint_interval_miles: "25" });
  const [routes, setRoutes] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [forecastHour, setForecastHour] = useState(0);
  const [demoMode, setDemoMode] = useState(false);
  const [backendStatus, setBackendStatus] = useState("checking");

  useEffect(() => {
    let active = true;
    let timer;
    const checkBackend = async () => {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 25000);
      try {
        const response = await fetch(`${API_BASE}/api/health/`, {
          method: "GET",
          cache: "no-store",
          signal: controller.signal,
        });
        const data = await response.json();
        if (active) setBackendStatus(response.ok && data.status === "ok" ? "online" : "offline");
      } catch {
        if (active) setBackendStatus("offline");
      } finally {
        clearTimeout(timeout);
      }
    };
    checkBackend();
    timer = setInterval(checkBackend, 60000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const displayedRoutes = demoMode ? routes.map(addDemoWeather) : routes;

  const selected = displayedRoutes.find(route => route.route_id === selectedId);
  const visiblePoints = (selected?.checkpoints || []).filter(point => {
    const hours = (new Date(point.eta_utc).getTime() - new Date(selected?.checkpoints?.[0]?.eta_utc || point.eta_utc).getTime()) / 3600000;
    return hours <= forecastHour + 0.5;
  });

  function update(key, value) { setForm(current => ({ ...current, [key]: value })); }

  async function submit(event) {
    event.preventDefault();

    const origin = form.origin.trim();
    const destination = form.destination.trim();
    const departure = new Date(form.departure_datetime);
    const loadWeight = Number(form.load_weight_lb);
    const interval = Number(form.checkpoint_interval_miles);

    if (!origin || !destination) {
      setError("Please enter both an origin and a destination.");
      return;
    }
    if (origin.toLowerCase() === destination.toLowerCase()) {
      setError("Origin and destination must be different.");
      return;
    }
    if (!form.departure_datetime || Number.isNaN(departure.getTime())) {
      setError("Please select a valid departure date and time.");
      return;
    }
    if (!Number.isFinite(loadWeight) || loadWeight < 0) {
      setError("Truck load must be a valid number greater than or equal to zero.");
      return;
    }
    if (![10, 25, 50].includes(interval)) {
      setError("Please choose a checkpoint interval of 10, 25, or 50 miles.");
      return;
    }

    setLoading(true);
    setError("");
    setRoutes([]);
    setSelectedId("");
    setDemoMode(false);

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 90000);
    try {
      const response = await fetch(`${API_BASE}/api/routes/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          ...form,
          origin,
          destination,
          departure_datetime: departure.toISOString(),
          load_weight_lb: loadWeight,
          checkpoint_interval_miles: interval,
        }),
      });
      const responseText = await response.text();
      let data;
      try {
        data = responseText ? JSON.parse(responseText) : {};
      } catch {
        const preview = responseText.replace(/<[^>]*>/g, " ").replace(/\\s+/g, " ").trim().slice(0, 180);
        throw new Error(`Backend returned a non-JSON response (HTTP ${response.status}). ${preview || "The response was empty."}`);
      }
      if (!response.ok) {
        throw new Error([data.error || `Route calculation failed (HTTP ${response.status}).`, data.detail ? `Backend detail: ${data.detail}` : ""].filter(Boolean).join(" — "));
      }
      setRoutes(data.routes || []);
      setSelectedId(data.recommended_route_id || data.routes?.[0]?.route_id || "");
      if (!data.routes?.length) setError("No routes were returned by the routing provider.");
    } catch (err) {
      if (err.name === "AbortError") {
        setError("The request took longer than 90 seconds and was stopped. The free backend may be waking up, or a provider may be slow. Please try again.");
      } else if (err instanceof TypeError) {
        setError(`Could not connect to the backend. Check your internet connection and try again. Backend URL: ${API_BASE}`);
      } else {
        setError(`${err.message} Backend URL: ${API_BASE}. If this is a 5xx response, check the backend service logs in Render.`);
      }
    } finally {
      clearTimeout(timeout);
      setLoading(false);
    }
  }

  return <div className="app-shell">
    <header className="topbar"><div className="brand-mark">S</div><div><div className="brand">SPOTTER</div><div className="tagline">WEATHER-AWARE TRUCK ROUTING</div></div><span className="live-label">ROUTE INTELLIGENCE</span><span title="Backend availability check; external routing and weather providers are checked when you calculate a trip." style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 7, fontSize: 11, fontWeight: 700, color: backendStatus === "online" ? "#16794b" : backendStatus === "offline" ? "#b42318" : "#64748b" }}><i style={{ width: 8, height: 8, borderRadius: "50%", background: backendStatus === "online" ? "#22a06b" : backendStatus === "offline" ? "#e05252" : "#d69e2e", display: "inline-block" }} />{backendStatus === "online" ? "BACKEND ONLINE" : backendStatus === "offline" ? "BACKEND UNAVAILABLE" : "CHECKING BACKEND"}</span></header>
    <main className="page">
      <section className="intro"><div className="eyebrow">SAFER JOURNEYS START HERE</div><h1>Plan routes around<br /><span>the weather.</span></h1><p>Compare driving routes, inspect forecast conditions at checkpoints, and identify weather risks before your truck departs.</p></section>
      <section className="planner panel">
        <div className="section-heading"><div><span className="step">01</span><h2>Trip details</h2></div><span className="muted">Enter your journey information</span></div>
        <form onSubmit={submit}>
          <div className="form-grid">
            <label>ORIGIN<input required value={form.origin} onChange={e => update("origin", e.target.value)} placeholder="e.g. Chennai, India" /></label>
            <label>DESTINATION<input required value={form.destination} onChange={e => update("destination", e.target.value)} placeholder="e.g. Bengaluru, India" /></label>
            <label>DEPARTURE DATE & TIME<input required type="datetime-local" value={form.departure_datetime} onChange={e => update("departure_datetime", e.target.value)} /></label>
            <label>TRUCK LOAD (LB)<input required min="0" type="number" value={form.load_weight_lb} onChange={e => update("load_weight_lb", e.target.value)} /></label>
            <label>CHECKPOINT INTERVAL<select value={form.checkpoint_interval_miles} onChange={e => update("checkpoint_interval_miles", e.target.value)}><option value="10">Every 10 miles</option><option value="25">Every 25 miles</option><option value="50">Every 50 miles</option></select></label>
          </div>
          <button className="primary-button" disabled={loading}>{loading ? "Calculating routes…" : "Find weather-aware routes"} <span>→</span></button>
        </form>
        {error && <div className="error-box">{error}</div>}
      </section>
      {routes.length > 0 && <>
        <section className="results-head"><div><div className="eyebrow">02 / ROUTE ANALYSIS</div><h2>Available route options</h2><p className="muted">Showing {routes.length} route option(s) returned by the routing provider.</p></div></section>
        <div className="route-layout">
          <section className="route-list">
            {displayedRoutes.map(route => <button key={route.route_id} className={`route-card ${selectedId === route.route_id ? "active" : ""}`} onClick={() => { setSelectedId(route.route_id); setForecastHour(0); }}>
              <div className="route-card-top"><strong>{route.name}</strong>{route.recommended && <span className="recommended">BEST MATCH</span>}</div>
              <div className="route-stats"><div><b>{route.distance_miles}</b><small>miles</small></div><div><b>{route.duration_hours}h</b><small>drive time</small></div><div><b>{route.summary.severe_miles}</b><small>severe miles</small></div></div>
              <div className="risk-line"><span className="risk-dot" style={{ background: riskColor[route.summary.no_travel ? "No Travel" : route.summary.severe_miles > 0 ? "Severe" : route.summary.high_miles > 0 ? "High" : "Low"] }} />{route.summary.no_travel ? "No Travel condition detected" : `${route.summary.high_miles} high-risk miles · ${route.summary.severe_miles} severe-risk miles`}</div>
              {route.recommended && <p className="recommendation-reason">{recommendationReason(route, displayedRoutes)}</p>}
            </button>)}
          </section>
          <section className="panel map-panel"><div className="map-title"><div><span className="step">03</span><h2>Route weather map</h2></div><span className="muted">Select a route to inspect checkpoints</span></div><div className="demo-control"><button type="button" className="secondary-button" onClick={() => setDemoMode(value => !value)}>{demoMode ? "Show live forecast" : "Preview all risk colours"}</button>{demoMode && <p className="demo-note">DEMO MODE — simulated weather for visual demonstration only. Not a real forecast.</p>}</div><MapView routes={displayedRoutes} selectedId={selectedId} /><div className="legend">{Object.entries(riskColor).map(([name, color]) => <span key={name}><i style={{ background: color }} />{name}</span>)}</div></section>
        </div>
        {selected && <section className="panel checkpoint-panel"><div className="section-heading"><div><span className="step">04</span><h2>Checkpoint forecast</h2></div><strong>{selected.checkpoints.length} checkpoints</strong></div><label className="slider-label">Forecast timeline: first checkpoint to 48 hours <b>{forecastHour}h</b><input type="range" min="0" max="48" step="1" value={forecastHour} onChange={e => setForecastHour(Number(e.target.value))} /></label><div className="checkpoint-grid">{visiblePoints.map((point, i) => <article className="checkpoint" key={i}><div className="checkpoint-top"><b>Mile {point.distance_miles}</b><span className="risk-pill" style={{ background: riskColor[point.risk_level] }}>{point.risk_level}</span></div><small>{new Date(point.eta_utc).toLocaleString()}</small><div className="weather-values"><span>Wind <b>{point.weather.wind_mph.toFixed(1)} mph</b></span><span>Rain <b>{point.weather.rain_in_per_hour.toFixed(2)} in/h</b></span><span>Snow <b>{point.weather.snow_in_per_hour.toFixed(2)} in/h</b></span></div></article>)}</div>{visiblePoints.length === 0 && <p className="muted">No checkpoint falls within this selected time window.</p>}</section>}
      </>}
      <footer>SPOTTER · Weather-aware logistics planning <span>Forecasts are estimates, not a guarantee of road conditions.</span></footer>
    </main>
  </div>;
}
