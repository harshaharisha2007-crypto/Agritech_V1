"""7-day agricultural weather forecast and city autocomplete proxy (WeatherAPI + Open-Meteo)."""

from datetime import datetime
import httpx
from fastapi import APIRouter, HTTPException, Query

from app.config import get_settings
from app.services.cache import api_cache

router = APIRouter(tags=["Weather"])

WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
}


def _fmt_time(iso_str: str) -> str:
    if iso_str and "T" in iso_str:
        return datetime.fromisoformat(iso_str).strftime("%I:%M %p")
    return "--:--"


def _fmt_day_label(date_str: str, idx: int) -> str:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        if idx == 0:
            return "Today"
        if idx == 1:
            return "Tomorrow"
        return dt.strftime("%a, %d %b")
    except ValueError:
        return date_str


def _compute_agri_advisory(rain_prob: float, rain_mm: float, wind_kph: float, et0: float | None) -> dict:
    """Derive practical spraying & irrigation guidance directly from forecast values."""
    if rain_prob >= 50 or rain_mm >= 5:
        spray = "Avoid spraying (high rain wash-off risk)"
    elif wind_kph >= 18:
        spray = "Avoid spraying (high wind drift risk)"
    else:
        spray = "Good window for foliar spray (morning/evening)"

    if rain_mm >= 10:
        irrigation = "Skip irrigation — sufficient rainfall expected"
    elif et0 is not None and et0 >= 4.5 and rain_mm < 2:
        irrigation = f"High water loss (ET₀ {et0:.1f} mm) — schedule irrigation"
    else:
        irrigation = "Normal soil moisture check recommended"

    return {"spray_advisory": spray, "irrigation_advisory": irrigation}


async def _fetch_open_meteo_7day(lat: float, lon: float, city_name: str, region: str) -> dict:
    """Fetch 7-day agricultural forecast + live soil moisture from Open-Meteo."""
    async with httpx.AsyncClient(timeout=12.0) as client:
        wx_res = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": (
                    "temperature_2m,relative_humidity_2m,apparent_temperature,"
                    "weather_code,wind_speed_10m,soil_temperature_0cm,soil_moisture_0_to_1cm"
                ),
                "daily": (
                    "weather_code,temperature_2m_max,temperature_2m_min,"
                    "precipitation_sum,precipitation_probability_max,"
                    "wind_speed_10m_max,uv_index_max,et0_fao_evapotranspiration,sunrise,sunset"
                ),
                "timezone": "auto",
                "forecast_days": 7,
            },
        )
        wx_res.raise_for_status()
        wx = wx_res.json()

    cur = wx.get("current", {})
    daily = wx.get("daily", {})
    dates = daily.get("time") or []
    codes = daily.get("weather_code") or []
    tmax = daily.get("temperature_2m_max") or []
    tmin = daily.get("temperature_2m_min") or []
    rain_sum = daily.get("precipitation_sum") or []
    rain_prob = daily.get("precipitation_probability_max") or []
    wind_max = daily.get("wind_speed_10m_max") or []
    uv_max = daily.get("uv_index_max") or []
    et0_list = daily.get("et0_fao_evapotranspiration") or []
    sunrises = daily.get("sunrise") or []
    sunsets = daily.get("sunset") or []

    forecast_days = []
    for i, d_str in enumerate(dates):
        d_code = int(codes[i]) if i < len(codes) and codes[i] is not None else 0
        d_rain_mm = float(rain_sum[i] or 0) if i < len(rain_sum) else 0.0
        d_rain_prob = float(rain_prob[i] or 0) if i < len(rain_prob) else 0.0
        d_wind = float(wind_max[i] or 0) if i < len(wind_max) else 0.0
        d_et0 = float(et0_list[i]) if i < len(et0_list) and et0_list[i] is not None else None
        advisory = _compute_agri_advisory(d_rain_prob, d_rain_mm, d_wind, d_et0)

        forecast_days.append({
            "date": d_str,
            "label": _fmt_day_label(d_str, i),
            "day": {
                "maxtemp_c": tmax[i] if i < len(tmax) else None,
                "mintemp_c": tmin[i] if i < len(tmin) else None,
                "avgtemp_c": round(((tmax[i] or 0) + (tmin[i] or 0)) / 2, 1)
                if i < len(tmax) and i < len(tmin) and tmax[i] is not None and tmin[i] is not None
                else None,
                "totalprecip_mm": round(d_rain_mm, 1),
                "daily_chance_of_rain": int(d_rain_prob),
                "maxwind_kph": round(d_wind, 1),
                "uv": uv_max[i] if i < len(uv_max) else None,
                "et0_mm": round(d_et0, 2) if d_et0 is not None else None,
                "condition": {
                    "text": WEATHER_CODES.get(d_code, "Clear"),
                    "code": d_code,
                },
            },
            "astro": {
                "sunrise": _fmt_time(sunrises[i]) if i < len(sunrises) else "--:--",
                "sunset": _fmt_time(sunsets[i]) if i < len(sunsets) else "--:--",
            },
            "agri_advisory": advisory,
        })

    cur_code = int(cur.get("weather_code", 0))
    soil_m = cur.get("soil_moisture_0_to_1cm")
    return {
        "location": {"name": city_name, "region": region, "lat": lat, "lon": lon},
        "current": {
            "temp_c": cur.get("temperature_2m", 0),
            "feelslike_c": cur.get("apparent_temperature", cur.get("temperature_2m", 0)),
            "wind_kph": cur.get("wind_speed_10m", 0),
            "humidity": cur.get("relative_humidity_2m", 0),
            "vis_km": 10,
            "soil_temp_c": cur.get("soil_temperature_0cm"),
            "soil_moisture_pct": round(soil_m * 100, 1) if soil_m is not None else None,
            "condition": {
                "text": WEATHER_CODES.get(cur_code, "Clear"),
                "code": cur_code,
            },
        },
        "forecast": {"forecastday": forecast_days},
        "source": "open-meteo",
    }


async def _resolve_coordinates(query: str) -> tuple[float, float, str, str]:
    lat_lon = query.split(",")
    if len(lat_lon) == 2:
        try:
            lat, lon = float(lat_lon[0].strip()), float(lat_lon[1].strip())
            return lat, lon, f"{lat:.2f}, {lon:.2f}", "GPS Location"
        except ValueError:
            pass

    async with httpx.AsyncClient(timeout=10.0) as client:
        geo_res = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": query, "count": 5, "language": "en", "format": "json"},
        )
        results = geo_res.json().get("results") or []
        if not results:
            raise HTTPException(status_code=404, detail="Location not found")
        # Prefer Indian locations when matches exist
        indian = [r for r in results if (r.get("country_code") or "").upper() == "IN"]
        top = indian[0] if indian else results[0]
        return (
            top["latitude"],
            top["longitude"],
            top.get("name", query),
            top.get("admin1") or top.get("country", ""),
        )


@router.get("/weather")
async def get_weather(q: str = Query(..., min_length=1)):
    cache_key = f"wx7:{q.lower().strip()}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    lat = lon = None
    city_name = q
    region = ""
    weatherapi_current = None

    if settings.weather_api_key:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://api.weatherapi.com/v1/current.json",
                    params={"key": settings.weather_api_key, "q": q, "aqi": "no"},
                )
                if resp.status_code != 200 and "," not in q:
                    search_resp = await client.get(
                        "https://api.weatherapi.com/v1/search.json",
                        params={"key": settings.weather_api_key, "q": q},
                    )
                    if search_resp.status_code == 200 and search_resp.json():
                        first = search_resp.json()[0]
                        resp = await client.get(
                            "https://api.weatherapi.com/v1/current.json",
                            params={
                                "key": settings.weather_api_key,
                                "q": f"{first['lat']},{first['lon']}",
                                "aqi": "no",
                            },
                        )
                if resp.status_code == 200:
                    wdata = resp.json()
                    loc = wdata.get("location", {})
                    lat = loc.get("lat")
                    lon = loc.get("lon")
                    city_name = loc.get("name") or q
                    region = loc.get("region") or loc.get("country") or ""
                    weatherapi_current = wdata.get("current")
        except Exception:
            pass

    if lat is None or lon is None:
        lat, lon, city_name, region = await _resolve_coordinates(q)

    data = await _fetch_open_meteo_7day(lat, lon, city_name, region)
    if weatherapi_current:
        # Enrich current observation with WeatherAPI visibility & icon if available
        data["current"]["vis_km"] = weatherapi_current.get("vis_km", data["current"]["vis_km"])
        if weatherapi_current.get("condition", {}).get("icon"):
            data["current"]["condition"]["icon"] = weatherapi_current["condition"]["icon"]
        data["source"] = "weatherapi+open-meteo"

    api_cache.set(cache_key, data, ttl_seconds=900)
    return data


@router.get("/weather/search")
async def search_weather_cities(q: str = Query(..., min_length=2)):
    cache_key = f"wx_search:{q.lower().strip()}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    settings = get_settings()
    if settings.weather_api_key:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    "https://api.weatherapi.com/v1/search.json",
                    params={"key": settings.weather_api_key, "q": q},
                )
                if resp.status_code == 200 and resp.json():
                    cities = resp.json()
                    api_cache.set(cache_key, cities, ttl_seconds=3600)
                    return cities
        except Exception:
            pass

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": q, "count": 8, "language": "en", "format": "json"},
        )
        results = resp.json().get("results", []) if resp.status_code == 200 else []
    cities = [
        {
            "name": r.get("name", ""),
            "region": r.get("admin1", ""),
            "country": r.get("country", ""),
            "lat": r.get("latitude"),
            "lon": r.get("longitude"),
        }
        for r in results
    ]
    api_cache.set(cache_key, cities, ttl_seconds=3600)
    return cities
