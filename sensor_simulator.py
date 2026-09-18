"""
Wheat Farming Digital Twin - Sensor Simulator
------------------------------------------------
Simulates IoT sensor readings (soil moisture, temperature, humidity,
pH, NPK levels, solar radiation, and wheat growth stage), blends in
REAL live weather data from the Open-Meteo API (free, no API key
needed), and uploads everything to Firebase Firestore.

Before running:
1. Place your Firebase service account JSON key in the SAME folder as
   this script.
2. Update SERVICE_ACCOUNT_FILE below with the exact filename.
3. Install the required libraries:
       pip install firebase-admin requests
"""

import time
import random
import requests
from datetime import datetime, timezone

import firebase_admin
from firebase_admin import credentials, firestore

# ---------------------------------------------------------
# 1. CONFIGURATION - update this filename if it changes
# ---------------------------------------------------------
SERVICE_ACCOUNT_FILE = "wheat-digital-twin-firebase-adminsdk-fbsvc-4510801890.json"

# How often to generate a new reading (in seconds)
INTERVAL_SECONDS = 5

# How many farm sensor nodes to simulate (e.g. 3 = 3 different field zones)
NUMBER_OF_SENSORS = 3

# Farm location, used to fetch REAL weather data (Open-Meteo needs
# latitude/longitude, not an address). Default is set to Jobner,
# Rajasthan - update if your farm is elsewhere.
FARM_LATITUDE = 26.98
FARM_LONGITUDE = 75.42

# How often to refresh the REAL weather data (in seconds). Weather
# doesn't change every few seconds like sensor readings do, so we
# fetch it less frequently to avoid hammering the free API.
WEATHER_REFRESH_SECONDS = 300  # 5 minutes

# Wheat growth stages, in order. The simulator slowly progresses through
# these as "time" passes, just like a real crop cycle.
GROWTH_STAGES = [
    "Germination",
    "Seedling",
    "Tillering",
    "Stem extension",
    "Booting",
    "Heading",
    "Ripening",
]

# ---------------------------------------------------------
# 2. CONNECT TO FIREBASE
# ---------------------------------------------------------
cred = credentials.Certificate(SERVICE_ACCOUNT_FILE)
firebase_admin.initialize_app(cred)
db = firestore.client()

print("Connected to Firebase project successfully.")
print(f"Simulating {NUMBER_OF_SENSORS} sensor(s), sending data every {INTERVAL_SECONDS}s.")
print("Press Ctrl+C to stop.\n")

# ---------------------------------------------------------
# 3. SIMULATE SENSOR READINGS
# ---------------------------------------------------------

# Track a slowly-changing "growth progress" per sensor so readings feel
# realistic instead of totally random each time.
sensor_state = {
    sensor_id: {"growth_index": 0, "reading_count": 0}
    for sensor_id in range(1, NUMBER_OF_SENSORS + 1)
}


def fetch_real_weather():
    """
    Fetch REAL current weather for the farm location using Open-Meteo
    (free, no API key required). Returns a dict, or None if the
    request fails (e.g. no internet) so the simulator can keep running
    even if weather data is temporarily unavailable.
    """
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={FARM_LATITUDE}&longitude={FARM_LONGITUDE}"
        "&current=temperature_2m,relative_humidity_2m,precipitation,"
        "wind_speed_10m,shortwave_radiation"
    )
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        current = response.json().get("current", {})
        return {
            "real_air_temp_celsius": current.get("temperature_2m"),
            "real_humidity_percent": current.get("relative_humidity_2m"),
            "real_rainfall_mm": current.get("precipitation"),
            "real_wind_speed_kmh": current.get("wind_speed_10m"),
            "real_solar_radiation_wm2": current.get("shortwave_radiation"),
        }
    except requests.exceptions.RequestException as error:
        print(f"  (Weather fetch failed, continuing without it: {error})")
        return None


def generate_reading(sensor_id, weather_data):
    """Create one realistic fake sensor reading, plus real weather data."""
    state = sensor_state[sensor_id]

    # Advance growth stage slowly (every 20 readings, move to next stage)
    state["reading_count"] += 1
    if state["reading_count"] % 20 == 0 and state["growth_index"] < len(GROWTH_STAGES) - 1:
        state["growth_index"] += 1

    growth_stage = GROWTH_STAGES[state["growth_index"]]

    reading = {
        "sensor_id": f"sensor_{sensor_id}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "growth_stage": growth_stage,

        # --- Simulated soil sensors ---
        "soil_moisture_percent": round(random.uniform(20, 60), 1),
        "soil_ph": round(random.uniform(5.5, 7.5), 2),
        "nitrogen_ppm": round(random.uniform(20, 80), 1),
        "phosphorus_ppm": round(random.uniform(10, 50), 1),
        "potassium_ppm": round(random.uniform(100, 250), 1),

        # --- Simulated ambient sensors ---
        "temperature_celsius": round(random.uniform(15, 35), 1),
        "humidity_percent": round(random.uniform(30, 80), 1),
        "solar_radiation_wm2": round(random.uniform(100, 900), 1),
    }

    # --- Real external weather data (blended in, if available) ---
    if weather_data:
        reading.update(weather_data)

    return reading


def upload_reading(reading):
    """Push one reading into the Firestore 'sensor_readings' collection."""
    db.collection("sensor_readings").add(reading)


# ---------------------------------------------------------
# 4. MAIN LOOP
# ---------------------------------------------------------
last_weather_fetch_time = 0
cached_weather = None

try:
    while True:
        # Refresh real weather data only every WEATHER_REFRESH_SECONDS,
        # since it doesn't change second-to-second like sensors do.
        now = time.time()
        if now - last_weather_fetch_time >= WEATHER_REFRESH_SECONDS:
            print("Fetching real weather data...")
            cached_weather = fetch_real_weather()
            last_weather_fetch_time = now

        for sensor_id in range(1, NUMBER_OF_SENSORS + 1):
            reading = generate_reading(sensor_id, cached_weather)
            upload_reading(reading)
            print(
                f"[{reading['timestamp']}] {reading['sensor_id']} -> "
                f"Moisture: {reading['soil_moisture_percent']}%, "
                f"pH: {reading['soil_ph']}, "
                f"N-P-K: {reading['nitrogen_ppm']}-{reading['phosphorus_ppm']}-{reading['potassium_ppm']} ppm, "
                f"Temp: {reading['temperature_celsius']}C, "
                f"Humidity: {reading['humidity_percent']}%, "
                f"Solar: {reading['solar_radiation_wm2']} W/m2, "
                f"Stage: {reading['growth_stage']}"
                + (
                    f" | Real weather -> Temp: {cached_weather['real_air_temp_celsius']}C, "
                    f"Rain: {cached_weather['real_rainfall_mm']}mm, "
                    f"Wind: {cached_weather['real_wind_speed_kmh']}km/h"
                    if cached_weather else ""
                )
            )
        time.sleep(INTERVAL_SECONDS)

except KeyboardInterrupt:
    print("\nSimulation stopped by user.")
