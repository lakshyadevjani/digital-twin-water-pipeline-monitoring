"""
Wheat Farming Digital Twin - Virtual Field Model
---------------------------------------------------
This is the "Digital Twin" itself: it reads the latest sensor readings
from Firestore, interprets them against agronomic thresholds for wheat,
and produces:

  1. Individual stress flags (rule-based) for each parameter
  2. A single combined field health score (0-100, weighted)
  3. A written-back "field_status" document in Firestore representing
     the current virtual state of the field

Before running:
1. Keep your Firebase service account key outside this repository.
2. Set GOOGLE_APPLICATION_CREDENTIALS to the private file path.
3. Install the required library:
       pip install firebase-admin
"""

from datetime import datetime, timezone
from math import isfinite

from crop_phase_model import get_phase_for_readings

# ---------------------------------------------------------
# 1. CONFIGURATION
# ---------------------------------------------------------
NUMBER_OF_SENSORS = 3


# ===========================================================
# 2. AGRONOMIC SCORING MODEL
# ===========================================================
# Each scoring function maps a raw reading to a 0-100 sub-score based on
# how close it is to the optimal range for wheat. Values inside the
# optimal band score 100; the score decays the further outside it goes.
# These ranges are simplified, literature-informed approximations
# suitable for a prototype model (not a substitute for DSSAT/APSIM).

def score_range(value, low_ok, high_ok, low_fail, high_fail):
    """
    Generic scorer: 100 inside [low_ok, high_ok], 0 at or beyond
    [low_fail, high_fail], linearly interpolated in between.
    """
    if low_ok <= value <= high_ok:
        return 100
    if value < low_ok:
        if value <= low_fail:
            return 0
        return round((value - low_fail) / (low_ok - low_fail) * 100, 1)
    else:
        if value >= high_fail:
            return 0
        return round((high_fail - value) / (high_fail - high_ok) * 100, 1)


def score_moisture(value):
    return score_range(value, 30, 50, 15, 65)


def score_ph(value):
    return score_range(value, 6.0, 7.0, 5.0, 8.0)


def score_npk(nitrogen, phosphorus, potassium):
    n_score = score_range(nitrogen, 40, 70, 15, 90)
    p_score = score_range(phosphorus, 20, 40, 8, 55)
    k_score = score_range(potassium, 150, 220, 90, 260)
    return round((n_score + p_score + k_score) / 3, 1)


def score_temperature(value):
    return score_range(value, 15, 25, 5, 38)


def score_humidity(value):
    return score_range(value, 40, 70, 20, 90)


def score_solar(value):
    return score_range(value, 400, 900, 100, 1000)


# Relative importance of each factor in the overall health score.
WEIGHTS = {
    "moisture": 0.25,
    "npk": 0.25,
    "temperature": 0.20,
    "humidity": 0.15,
    "solar": 0.15,
}


def compute_stress_flags(reading):
    """Rule-based flags: plain-language warnings for out-of-range values."""
    flags = []
    missing_fields = []

    moisture = reading.get("soil_moisture_percent")
    if moisture is None:
        missing_fields.append("soil_moisture_percent")
    elif moisture < 25:
        flags.append("Drought stress: soil moisture critically low")
    elif moisture > 55:
        flags.append("Waterlogging risk: soil moisture too high")

    ph = reading.get("soil_ph")
    if ph is None:
        missing_fields.append("soil_ph")
    elif ph < 5.8:
        flags.append("Soil too acidic for optimal wheat growth")
    elif ph > 7.3:
        flags.append("Soil too alkaline for optimal wheat growth")

    nitrogen = reading.get("nitrogen_ppm")
    if nitrogen is None:
        missing_fields.append("nitrogen_ppm")
    elif nitrogen < 30:
        flags.append("Nitrogen deficiency detected")

    phosphorus = reading.get("phosphorus_ppm")
    if phosphorus is None:
        missing_fields.append("phosphorus_ppm")
    elif phosphorus < 15:
        flags.append("Phosphorus deficiency detected")

    potassium = reading.get("potassium_ppm")
    if potassium is None:
        missing_fields.append("potassium_ppm")
    elif potassium < 120:
        flags.append("Potassium deficiency detected")

    temp = reading.get("temperature_celsius")
    stage = reading.get("growth_stage", "")
    if temp is None:
        missing_fields.append("temperature_celsius")
    elif temp > 32 and stage in ("Booting", "Heading", "Ripening"):
        flags.append(f"Heat stress risk during {stage} \u2013 may affect grain fill")
    elif temp > 34:
        flags.append("General heat stress risk")
    elif temp < 10:
        flags.append("Cold stress risk")

    humidity = reading.get("humidity_percent")
    if humidity is None:
        missing_fields.append("humidity_percent")
    elif humidity > 75:
        flags.append("High humidity \u2013 elevated fungal disease risk")

    solar = reading.get("solar_radiation_wm2")
    if solar is None:
        missing_fields.append("solar_radiation_wm2")
    elif solar < 150:
        flags.append("Low sunlight \u2013 reduced photosynthesis expected")

    if missing_fields:
        flags.append(
            "Note: this reading is missing fields ("
            + ", ".join(missing_fields)
            + ") \u2013 likely from the basic dataset generator. "
            "Run sensor_simulator.py for full-parameter readings."
        )

    if not flags:
        flags.append("No stress conditions detected \u2013 field healthy")

    return flags


def compute_health_score(reading):
    """
    Combine individual sub-scores into one weighted 0-100 health score.
    Missing fields are excluded from the weighted average (rather than
    crashing or defaulting to 0), and weights are re-normalized across
    whatever fields are actually present.
    """
    sub_scores = {}

    if reading.get("soil_moisture_percent") is not None:
        sub_scores["moisture"] = score_moisture(reading["soil_moisture_percent"])

    if all(
        reading.get(k) is not None
        for k in ("nitrogen_ppm", "phosphorus_ppm", "potassium_ppm")
    ):
        sub_scores["npk"] = score_npk(
            reading["nitrogen_ppm"],
            reading["phosphorus_ppm"],
            reading["potassium_ppm"],
        )

    if reading.get("temperature_celsius") is not None:
        sub_scores["temperature"] = score_temperature(reading["temperature_celsius"])

    if reading.get("humidity_percent") is not None:
        sub_scores["humidity"] = score_humidity(reading["humidity_percent"])

    if reading.get("solar_radiation_wm2") is not None:
        sub_scores["solar"] = score_solar(reading["solar_radiation_wm2"])

    if not sub_scores:
        return 0.0, sub_scores

    active_weight = sum(WEIGHTS[k] for k in sub_scores)
    overall = sum(sub_scores[k] * WEIGHTS[k] for k in sub_scores) / active_weight
    return round(overall, 1), sub_scores


def classify_health(score):
    if score >= 80:
        return "Healthy"
    elif score >= 60:
        return "Moderate stress"
    elif score >= 40:
        return "Stressed"
    else:
        return "Critical"


READING_FIELDS = {
    "soil_moisture_percent": (0, 100), "soil_ph": (0, 14),
    "nitrogen_ppm": (0, 10000), "phosphorus_ppm": (0, 10000),
    "potassium_ppm": (0, 10000), "temperature_celsius": (-50, 80),
    "humidity_percent": (0, 100), "solar_radiation_wm2": (0, 2000),
}
GROWTH_STAGES = ("Germination", "Seedling", "Tillering", "Stem extension", "Booting", "Heading", "Ripening")


def normalize_reading(reading):
    """Allow incomplete legacy readings but never treat invalid input as a measured value."""
    if not isinstance(reading, dict):
        raise ValueError("Reading must be a mapping")
    clean = {"sensor_id": str(reading.get("sensor_id", "unknown"))[:64],
             "timestamp": reading.get("timestamp"),
             "growth_stage": reading.get("growth_stage") if reading.get("growth_stage") in GROWTH_STAGES else None}
    for key, (low, high) in READING_FIELDS.items():
        v = reading.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) and low <= v <= high:
            clean[key] = v
    return clean


def build_field_status(reading, crop_phase=None):
    """Produce the full digital twin status document for one reading."""
    reading = normalize_reading(reading)
    health_score, sub_scores = compute_health_score(reading)
    status = {
        "sensor_id": reading["sensor_id"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "based_on_reading_timestamp": reading.get("timestamp"),
        "growth_stage": reading.get("growth_stage"),
        "health_score": health_score,
        "health_classification": classify_health(health_score),
        "sub_scores": sub_scores,
        "sensor_values": {key: reading[key] for key in READING_FIELDS if key in reading},
        "complete_reading": all(key in reading for key in READING_FIELDS),
        "stress_flags": compute_stress_flags(reading),
    }
    if crop_phase is not None:
        status["crop_phase_number"] = crop_phase["phase_number"]
        status["crop_phase_name"] = crop_phase["phase_name"]
        status["cumulative_gdd"] = crop_phase["cumulative_gdd"]
        status["progress_in_phase_percent"] = crop_phase["progress_in_phase_percent"]
    return status


# ===========================================================
# 3. FIRESTORE INTEGRATION
# ===========================================================
def get_latest_reading(db, sensor_id):
    """Fetch the most recent reading for a given sensor from Firestore."""
    from firebase_admin import firestore

    query = (
        db.collection("sensor_readings")
        .where("sensor_id", "==", f"sensor_{sensor_id}")
        .order_by("timestamp", direction=firestore.Query.DESCENDING)
        .limit(1)
    )
    docs = list(query.stream())
    if not docs:
        return None
    return docs[0].to_dict()


def get_sensor_history(db, sensor_id):
    """
    Fetch all readings for a given sensor, used to accumulate Growing
    Degree Days across the sensor's full recorded history. For a
    long-running deployment this would be paginated or windowed; for
    this project's scale a single query is sufficient.
    """
    query = db.collection("sensor_readings").where(
        "sensor_id", "==", f"sensor_{sensor_id}"
    )
    docs = list(query.stream())
    return [d.to_dict() for d in docs]


def main():
    from cloud_access import connect_firestore
    db = connect_firestore()

    print("Connected to Firebase project successfully.")
    print("Computing Digital Twin field status from latest sensor readings...\n")

    all_statuses = []

    for sensor_id in range(1, NUMBER_OF_SENSORS + 1):
        reading = get_latest_reading(db, sensor_id)
        if reading is None:
            print(f"sensor_{sensor_id}: no readings found, skipping.")
            continue

        history = get_sensor_history(db, sensor_id)
        crop_phase = get_phase_for_readings(history) if len(history) >= 2 else None

        status = build_field_status(reading, crop_phase)
        all_statuses.append(status)

        # Write back to a new 'field_status' collection - this is the
        # "virtual twin" snapshot for this sensor zone.
        db.collection("field_status").add(status)

        print(
            f"[{status['sensor_id']}] Health: {status['health_score']}/100 "
            f"({status['health_classification']}), Stage label: {status['growth_stage']}"
        )
        if crop_phase:
            print(
                f"    Crop model phase: {crop_phase['phase_number']} "
                f"- {crop_phase['phase_name']} "
                f"({crop_phase['cumulative_gdd']} GDD accumulated, "
                f"{crop_phase['progress_in_phase_percent']}% through this phase)"
            )
        for flag in status["stress_flags"]:
            print(f"    - {flag}")
        print()

    # Aggregate a whole-field summary across all sensor zones
    if all_statuses:
        avg_score = round(
            sum(s["health_score"] for s in all_statuses) / len(all_statuses), 1
        )
        field_summary = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "average_health_score": avg_score,
            "field_classification": classify_health(avg_score),
            "sensor_count": len(all_statuses),
        }
        db.collection("field_status_summary").add(field_summary)

        print("=" * 50)
        print(
            f"WHOLE-FIELD SUMMARY: {avg_score}/100 "
            f"({field_summary['field_classification']})"
        )
        print("=" * 50)


if __name__ == "__main__":
    main()
