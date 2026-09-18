"""
Wheat Farming Digital Twin - Random Historical Dataset Generator
------------------------------------------------------------------
Generates a batch of random sensor readings (soil moisture, temperature,
humidity, and growth stage) with realistic past timestamps, and uploads
them all to Firebase Firestore in one go. Useful for quickly populating
your database with sample historical data to test dashboards/analytics,
instead of waiting for the live simulator to build up history over time.

Before running:
1. Place your Firebase service account JSON key in the SAME folder as
   this script.
2. Update SERVICE_ACCOUNT_FILE below with the exact filename.
3. Install the required library:
       pip install firebase-admin
"""

import random
from datetime import datetime, timedelta, timezone

import firebase_admin
from firebase_admin import credentials, firestore

# ---------------------------------------------------------
# 1. CONFIGURATION
# ---------------------------------------------------------
SERVICE_ACCOUNT_FILE = "wheat-digital-twin-firebase-adminsdk-fbsvc-4510801890.json"

# How many random readings to generate and upload
NUMBER_OF_READINGS = 100

# How many sensor zones to spread the readings across
NUMBER_OF_SENSORS = 3

# Spread the fake readings across the past N days, so they look like
# real historical data building up over time
DAYS_OF_HISTORY = 10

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
print(f"Generating {NUMBER_OF_READINGS} random readings spread across "
      f"the past {DAYS_OF_HISTORY} days...\n")

# ---------------------------------------------------------
# 3. GENERATE RANDOM READINGS
# ---------------------------------------------------------
now = datetime.now(timezone.utc)
readings = []

for i in range(NUMBER_OF_READINGS):
    sensor_id = random.randint(1, NUMBER_OF_SENSORS)

    # Random timestamp somewhere in the past DAYS_OF_HISTORY days
    random_offset = timedelta(
        days=random.uniform(0, DAYS_OF_HISTORY),
    )
    timestamp = now - random_offset

    # Growth stage roughly tied to how far back in time the reading is,
    # so older readings show earlier growth stages (a bit more realistic
    # than pure randomness)
    days_ago = random_offset.days
    stage_index = min(
        int((DAYS_OF_HISTORY - days_ago) / DAYS_OF_HISTORY * (len(GROWTH_STAGES) - 1)),
        len(GROWTH_STAGES) - 1,
    )

    reading = {
        "sensor_id": f"sensor_{sensor_id}",
        "timestamp": timestamp.isoformat(),
        "soil_moisture_percent": round(random.uniform(20, 60), 1),
        "temperature_celsius": round(random.uniform(15, 35), 1),
        "humidity_percent": round(random.uniform(30, 80), 1),
        "growth_stage": GROWTH_STAGES[stage_index],
    }
    readings.append(reading)

# Sort by timestamp so console output reads chronologically (oldest first)
readings.sort(key=lambda r: r["timestamp"])

# ---------------------------------------------------------
# 4. UPLOAD IN BATCHES (Firestore allows up to 500 writes per batch)
# ---------------------------------------------------------
batch = db.batch()
batch_count = 0

for reading in readings:
    doc_ref = db.collection("sensor_readings").document()
    batch.set(doc_ref, reading)
    batch_count += 1

    print(
        f"[{reading['timestamp']}] {reading['sensor_id']} -> "
        f"Moisture: {reading['soil_moisture_percent']}%, "
        f"Temp: {reading['temperature_celsius']}C, "
        f"Humidity: {reading['humidity_percent']}%, "
        f"Stage: {reading['growth_stage']}"
    )

    # Commit every 500 writes (Firestore batch limit)
    if batch_count == 500:
        batch.commit()
        batch = db.batch()
        batch_count = 0

# Commit any remaining writes
if batch_count > 0:
    batch.commit()

print(f"\nDone. Uploaded {len(readings)} random readings to Firestore.")
