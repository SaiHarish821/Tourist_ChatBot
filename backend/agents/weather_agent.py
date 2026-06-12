"""
agents/weather_agent.py – real-time weather + travel window advice
Uses Open-Meteo (free, no API key) for live weather data.
LLM generates contextual travel advice based on conditions.
"""
import logging
from typing import Any, Dict, Optional

import httpx

from backend.utils.maps import geocode

logger = logging.getLogger(__name__)

# WMO weather interpretation codes → human-readable label + icon
WMO_CODES: Dict[int, tuple] = {
    0:  ("Clear sky",            "☀️"),
    1:  ("Mainly clear",         "🌤️"),
    2:  ("Partly cloudy",        "⛅"),
    3:  ("Overcast",             "☁️"),
    45: ("Foggy",                "🌫️"),
    48: ("Icy fog",              "🌫️"),
    51: ("Light drizzle",        "🌦️"),
    53: ("Moderate drizzle",     "🌦️"),
    55: ("Dense drizzle",        "🌧️"),
    61: ("Slight rain",          "🌧️"),
    63: ("Moderate rain",        "🌧️"),
    65: ("Heavy rain",           "🌧️"),
    71: ("Slight snow",          "🌨️"),
    73: ("Moderate snow",        "🌨️"),
    75: ("Heavy snow",           "❄️"),
    80: ("Slight showers",       "🌦️"),
    81: ("Moderate showers",     "🌧️"),
    82: ("Violent showers",      "⛈️"),
    95: ("Thunderstorm",         "⛈️"),
    96: ("Thunderstorm + hail",  "⛈️"),
    99: ("Thunderstorm + hail",  "⛈️"),
}

MONTHLY_ADVICE: Dict[int, str] = {
    1:  "January is peak winter — ideal for South India travel. Cool, dry, and comfortable.",
    2:  "February stays pleasant and dry. One of the best months to visit.",
    3:  "March brings rising heat. Early mornings are still good for sightseeing.",
    4:  "April is hot and humid in South India. Plan indoor or coastal activities.",
    5:  "May is the hottest month. Hill stations like Ooty and Kodaikanal are ideal.",
    6:  "June marks the onset of Southwest Monsoon. Lush greenery but expect heavy rain.",
    7:  "July is peak monsoon. Kerala backwaters and waterfalls are spectacular.",
    8:  "August continues heavy rain. Some roads may be affected; check conditions.",
    9:  "September: monsoon eases in Tamil Nadu. Good for waterfalls and temples.",
    10: "October brings the Northeast Monsoon to Tamil Nadu. Cyclone vigilance advised.",
    11: "November has pleasant weather across most of South India post-monsoon.",
    12: "December is excellent — cool, festive, and ideal for all destinations.",
}


async def fetch_weather(lat: float, lng: float) -> Optional[Dict[str, Any]]:
    """Call Open-Meteo API for current conditions + 7-day forecast."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lng,
        "current": [
            "temperature_2m",
            "relative_humidity_2m",
            "apparent_temperature",
            "weather_code",
            "wind_speed_10m",
            "precipitation",
        ],
        "daily": [
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "wind_speed_10m_max",
        ],
        "timezone": "Asia/Kolkata",
        "forecast_days": 7,
    }
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            r = await client.get(url, params=params)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.warning(f"Open-Meteo fetch error: {e}")
            return None


def _parse_weather(data: Dict[str, Any], destination: str) -> Dict[str, Any]:
    """Parse Open-Meteo response into our internal weather dict."""
    cur = data.get("current", {})
    daily = data.get("daily", {})

    wmo = cur.get("weather_code", 0)
    condition, icon = WMO_CODES.get(wmo, ("Unknown", "🌡️"))

    temp_c = cur.get("temperature_2m")
    feels_c = cur.get("apparent_temperature")
    humidity = cur.get("relative_humidity_2m")
    wind_kph = cur.get("wind_speed_10m")
    precip_mm = cur.get("precipitation", 0)

    # Build 7-day forecast
    dates = daily.get("time", [])
    hi_temps = daily.get("temperature_2m_max", [])
    lo_temps = daily.get("temperature_2m_min", [])
    daily_codes = daily.get("weather_code", [])
    daily_precip = daily.get("precipitation_sum", [])

    forecast = []
    for i, date in enumerate(dates[:7]):
        code = daily_codes[i] if i < len(daily_codes) else 0
        _, day_icon = WMO_CODES.get(code, ("", "🌡️"))
        forecast.append({
            "date": date,
            "icon": day_icon,
            "hi": round(hi_temps[i]) if i < len(hi_temps) else None,
            "lo": round(lo_temps[i]) if i < len(lo_temps) else None,
            "rain_mm": round(daily_precip[i], 1) if i < len(daily_precip) else 0,
        })

    # Travel suitability score (0-100)
    score = 100
    if temp_c and temp_c > 38:
        score -= 30
    elif temp_c and temp_c > 34:
        score -= 15
    if precip_mm and precip_mm > 5:
        score -= 25
    elif precip_mm and precip_mm > 1:
        score -= 10
    if wmo in (65, 80, 81, 82, 95, 96, 99):
        score -= 20
    score = max(0, min(100, score))

    if score >= 80:
        suitability = "Excellent"
        suit_color = "sage"
    elif score >= 60:
        suitability = "Good"
        suit_color = "amber"
    elif score >= 40:
        suitability = "Fair"
        suit_color = "amber-dim"
    else:
        suitability = "Poor"
        suit_color = "coral"

    from datetime import datetime
    month = datetime.now().month
    monthly_tip = MONTHLY_ADVICE.get(month, "")

    return {
        "destination": destination,
        "current": {
            "condition": condition,
            "icon": icon,
            "temp_c": round(temp_c) if temp_c is not None else None,
            "feels_c": round(feels_c) if feels_c is not None else None,
            "humidity": humidity,
            "wind_kph": round(wind_kph) if wind_kph is not None else None,
            "precip_mm": round(precip_mm, 1),
        },
        "forecast": forecast,
        "suitability": suitability,
        "suitability_score": score,
        "suit_color": suit_color,
        "monthly_tip": monthly_tip,
    }


async def run_weather_agent(destination: str) -> Optional[Dict[str, Any]]:
    """
    Main entry point. Geocode destination, fetch weather, return structured data.
    Returns None if destination cannot be resolved or weather fetch fails.
    """
    if not destination:
        return None

    coords = await geocode(destination)
    if not coords:
        logger.warning(f"Weather agent: could not geocode '{destination}'")
        return None

    raw = await fetch_weather(coords["lat"], coords["lng"])
    if not raw:
        return None

    return _parse_weather(raw, destination)
