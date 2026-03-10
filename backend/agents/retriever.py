"""
Retriever Agent — The Foraging Bee 🐝
Fetches real-time weather for any Indian city via Open-Meteo (free, no key)
and generates physically coherent soil sensor simulation.
"""

import random
import math
import aiohttp
from datetime import datetime, timezone

# ── Indian city coordinates lookup ───────────────────────────────────────────
INDIAN_CITIES: dict[str, tuple[float, float]] = {
    "mumbai":      (19.076, 72.877), "delhi":       (28.679, 77.069),
    "bangalore":   (12.972, 77.594), "bengaluru":   (12.972, 77.594),
    "hyderabad":   (17.385, 78.487), "chennai":     (13.083, 80.270),
    "kolkata":     (22.572, 88.364), "pune":        (18.524, 73.856),
    "ahmedabad":   (23.023, 72.572), "jaipur":      (26.912, 75.787),
    "surat":       (21.170, 72.831), "lucknow":     (26.847, 80.947),
    "kanpur":      (26.449, 80.331), "nagpur":      (21.146, 79.082),
    "indore":      (22.719, 75.857), "bhopal":      (23.259, 77.413),
    "visakhapatnam":(17.686, 83.218),"patna":       (25.594, 85.138),
    "vadodara":    (22.307, 73.182), "ghaziabad":   (28.669, 77.438),
    "ludhiana":    (30.901, 75.857), "agra":        (27.176, 78.008),
    "nashik":      (19.997, 73.790), "faridabad":   (28.408, 77.317),
    "meerut":      (28.984, 77.706), "rajkot":      (22.303, 70.802),
    "varanasi":    (25.317, 83.013), "srinagar":    (34.083, 74.797),
    "aurangabad":  (19.877, 75.343), "dhanbad":     (23.795, 86.430),
    "amritsar":    (31.638, 74.873), "allahabad":   (25.435, 81.846),
    "prayagraj":   (25.435, 81.846), "ranchi":      (23.344, 85.310),
    "coimbatore":  (11.017, 76.956), "jabalpur":    (23.181, 79.987),
    "guwahati":    (26.145, 91.736), "chandigarh":  (30.740, 76.779),
    "thiruvananthapuram": (8.524, 76.936),
    "kochi":       (9.931, 76.267),  "mysuru":      (12.297, 76.639),
    "mysore":      (12.297, 76.639), "hubli":       (15.362, 75.124),
    "mangalore":   (12.914, 74.856), "madurai":     (9.919, 78.119),
    "jodhpur":     (26.292, 73.017), "raipur":      (21.251, 81.629),
    "kota":        (25.180, 75.839), "gwalior":     (26.218, 78.182),
    "tirupati":    (13.629, 79.419), "vijayawada":  (16.506, 80.648),
    "noida":       (28.535, 77.391), "gurugram":    (28.459, 77.026),
    "gurgaon":     (28.459, 77.026),
}


def resolve_city(city: str) -> tuple[float, float]:
    """Return (lat, lon) for a city name. Falls back to Delhi if unknown."""
    key = city.lower().strip()
    return INDIAN_CITIES.get(key, (28.679, 77.069))


async def fetch_weather(latitude: float, longitude: float) -> dict:
    """
    Fetch current weather from Open-Meteo API.
    Free, no API key, covers all of India.
    Docs: https://open-meteo.com/en/docs
    """
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={latitude}&longitude={longitude}"
        "&current=temperature_2m,relative_humidity_2m,precipitation,"
        "weather_code,wind_speed_10m,uv_index,apparent_temperature"
        "&hourly=precipitation_probability"
        "&forecast_days=1"
        "&timezone=Asia%2FKolkata"
    )
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    cur = data.get("current", {})
                    hourly = data.get("hourly", {})
                    rain_prob = hourly.get("precipitation_probability", [0])[0]

                    return {
                        "temperature_c":    round(cur.get("temperature_2m", 28), 1),
                        "feels_like_c":     round(cur.get("apparent_temperature", 28), 1),
                        "humidity_pct":     cur.get("relative_humidity_2m", 60),
                        "uv_index":         cur.get("uv_index", 5),
                        "precipitation_mm": round(cur.get("precipitation", 0), 1),
                        "wind_speed_kmh":   round(cur.get("wind_speed_10m", 10), 1),
                        "rain_probability_pct": rain_prob,
                        "weather_code":     cur.get("weather_code", 0),
                        "phrase":           _weather_phrase(cur.get("weather_code", 0)),
                        "source":           "open_meteo_live",
                    }
    except Exception as e:
        pass  # Fall through to mock

    # Fallback mock weather (keeps demo working offline)
    return _mock_weather(latitude)


def _weather_phrase(code: int) -> str:
    if code == 0:           return "Clear sky"
    elif code <= 3:         return "Partly cloudy"
    elif code <= 49:        return "Foggy / hazy"
    elif code <= 67:        return "Rainy"
    elif code <= 77:        return "Snowy"
    elif code <= 82:        return "Rain showers"
    elif code <= 99:        return "Thunderstorm"
    return "Variable conditions"


def _mock_weather(lat: float) -> dict:
    """Latitude-aware mock weather for Indian cities."""
    if lat > 28:      temp, humid, uv = 24, 55, 5   # North India
    elif lat > 20:    temp, humid, uv = 31, 65, 8   # Central India
    else:             temp, humid, uv = 33, 78, 9   # South India
    return {
        "temperature_c": temp + random.uniform(-2, 2),
        "feels_like_c":  temp + 2,
        "humidity_pct":  humid + random.randint(-5, 5),
        "uv_index":      uv,
        "precipitation_mm": 0.0,
        "wind_speed_kmh":   random.randint(8, 20),
        "rain_probability_pct": 15,
        "weather_code":     1,
        "phrase":           "Partly cloudy (estimated)",
        "source":           "mock_fallback",
    }


def simulate_soil(weather: dict, days_since_rain: int = 2) -> dict:
    """
    Physically coherent soil sensor simulation.

    Moisture model:
      - Starts at field capacity (~65%) after rain
      - Drops ~4%/day in hot/dry conditions, ~2%/day in cool/humid
      - Spikes toward 70% if recent heavy rainfall
    """
    temp     = weather.get("temperature_c", 28)
    humidity = weather.get("humidity_pct", 60)
    precip   = weather.get("precipitation_mm", 0)

    # Daily moisture loss rate
    evap_rate = 4.0 if temp > 30 else 2.5
    evap_rate *= (1 - humidity / 150)   # High humidity slows evaporation

    # Moisture: drops from 65% field capacity
    base_moisture = 65 - (evap_rate * min(days_since_rain, 10))
    if precip > 2:
        base_moisture = min(85, base_moisture + precip * 3)
    moisture = max(15, min(90, base_moisture + random.uniform(-3, 3)))

    # Soil temperature lags ambient by ~6h, dampened by moisture
    soil_temp = temp - (3 * (moisture / 60)) + random.uniform(-0.5, 0.5)

    # pH: stable between 5.5–7.5, drifts slightly based on rainfall
    ph = 6.5 + (0.3 if precip > 5 else -0.1) + random.uniform(-0.2, 0.2)
    ph = round(max(5.2, min(7.8, ph)), 1)

    # Nutrient proxy (NPK combined index 0-100, drops over time)
    npk = max(20, 80 - days_since_rain * 2 + random.randint(-5, 5))

    # Light in lux based on UV index
    lux = weather.get("uv_index", 5) * 9000 + random.randint(-2000, 2000)

    return {
        "soil_moisture_pct":    round(moisture, 1),
        "soil_temperature_c":   round(soil_temp, 1),
        "soil_ph":              ph,
        "npk_index":            npk,
        "light_lux":            max(0, lux),
        "last_watered_hours_ago": days_since_rain * 24 + random.randint(-4, 4),
        "source":               "simulated",
    }


async def retrieve_context(city: str, latitude: float | None = None, longitude: float | None = None) -> dict:
    """Main entry point — returns unified environmental context."""
    if latitude is None or longitude is None:
        latitude, longitude = resolve_city(city)

    weather = await fetch_weather(latitude, longitude)

    # Estimate days since last rain from precipitation data
    days_since_rain = 0 if weather["precipitation_mm"] > 1 else random.randint(1, 5)
    soil = simulate_soil(weather, days_since_rain)

    # Urban Heat Island heuristic: high UV + low humidity = UHI likely
    uhi_offset = 2.5 if weather["uv_index"] > 7 and weather["humidity_pct"] < 55 else 0
    effective_temp = weather["temperature_c"] + uhi_offset

    return {
        "weather": weather,
        "soil":    soil,
        "location": {
            "city":      city,
            "latitude":  latitude,
            "longitude": longitude,
        },
        "analysis": {
            "effective_temperature_c":      round(effective_temp, 1),
            "urban_heat_island_detected":   uhi_offset > 0,
            "watering_needed":              soil["soil_moisture_pct"] < 35,
            "good_planting_conditions":     18 <= effective_temp <= 34 and weather["humidity_pct"] >= 40,
            "days_since_rain":              days_since_rain,
            "high_uv_warning":              weather["uv_index"] >= 8,
        },
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
