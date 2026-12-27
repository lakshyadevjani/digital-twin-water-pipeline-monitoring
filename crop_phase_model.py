"""
Wheat Farming Digital Twin - Crop Phenology Model
------------------------------------------------------
This is a lightweight, custom Python-based crop model, used in place
of full DSSAT-CERES-Wheat or APSIM-Wheat simulations (which require
specialized calibration datasets and software beyond this project's
scope). It uses the same core concept those models are built on:
Growing Degree Days (GDD) - accumulated thermal time - to move the
crop through its four major phenological phases.

Reference thresholds are simplified, literature-informed approximations
for wheat (base temperature ~4.5C), suitable for a prototype digital
twin rather than a precision-agriculture production system.
"""

from datetime import datetime, timezone
from math import isfinite

BASE_TEMP_C = 4.5  # Below this, wheat accumulates no meaningful growth

PHASES = [
    {
        "phase": 1,
        "name": "Germination & Emergence",
        "gdd_min": 0,
        "gdd_max": 150,
        "includes_stages": ["Germination"],
    },
    {
        "phase": 2,
        "name": "Vegetative Growth",
        "gdd_min": 150,
        "gdd_max": 600,
        "includes_stages": ["Seedling", "Tillering", "Stem extension"],
    },
    {
        "phase": 3,
        "name": "Reproductive Growth",
        "gdd_min": 600,
        "gdd_max": 1000,
        "includes_stages": ["Booting", "Heading"],
    },
    {
        "phase": 4,
        "name": "Grain Filling & Maturation",
        "gdd_min": 1000,
        "gdd_max": 1600,
        "includes_stages": ["Ripening"],
    },
]


def compute_cumulative_gdd(readings):
    """
    Accumulate Growing Degree Days from a time-ordered list of sensor
    readings (each a dict with 'timestamp' and 'temperature_celsius').

    GDD accumulation follows the standard approach used in crop models
    like CERES-Wheat: for each interval between readings, degree-hours
    above the base temperature are summed and converted to degree-days.
    """
    if len(readings) < 2:
        return 0.0

    points = []
    for reading in readings:
        try:
            ts = datetime.fromisoformat(reading["timestamp"])
            ts = ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)
            temp = reading["temperature_celsius"]
            if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not -50 <= temp <= 80 or not isfinite(temp):
                continue
            points.append((ts, temp))
        except (KeyError, TypeError, ValueError):
            continue
    ordered = sorted(points)
    cumulative = 0.0

    for i in range(1, len(ordered)):
        t_prev, temp_prev = ordered[i - 1]
        t_curr, temp_curr = ordered[i]
        hours_elapsed = (t_curr - t_prev).total_seconds() / 3600
        if hours_elapsed <= 0:
            continue

        avg_temp = (temp_prev + temp_curr) / 2
        degree_hours_above_base = max(0, avg_temp - BASE_TEMP_C) * hours_elapsed
        cumulative += degree_hours_above_base / 24  # convert to degree-days

    return round(cumulative, 2)


def classify_phase(cumulative_gdd):
    """
    Map accumulated GDD to one of the four wheat growth phases,
    including progress within the current phase.
    """
    if not isinstance(cumulative_gdd, (int, float)) or isinstance(cumulative_gdd, bool) or not 0 <= cumulative_gdd or not isfinite(cumulative_gdd):
        raise ValueError("GDD must be finite and nonnegative")
    for phase_info in PHASES:
        if phase_info["gdd_min"] <= cumulative_gdd < phase_info["gdd_max"]:
            span = phase_info["gdd_max"] - phase_info["gdd_min"]
            progress = round(
                (cumulative_gdd - phase_info["gdd_min"]) / span * 100, 1
            )
            return {
                "phase_number": phase_info["phase"],
                "phase_name": phase_info["name"],
                "cumulative_gdd": cumulative_gdd,
                "progress_in_phase_percent": progress,
                "gdd_to_next_phase": round(phase_info["gdd_max"] - cumulative_gdd, 1),
            }

    # Beyond the last phase's threshold: crop is fully mature / ready for harvest
    last = PHASES[-1]
    return {
        "phase_number": last["phase"],
        "phase_name": last["name"] + " (mature, ready for harvest)",
        "cumulative_gdd": cumulative_gdd,
        "progress_in_phase_percent": 100.0,
        "gdd_to_next_phase": 0,
    }


def get_phase_for_readings(readings):
    """Convenience wrapper: readings in, phase classification out."""
    gdd = compute_cumulative_gdd(readings)
    return classify_phase(gdd)


if __name__ == "__main__":
    # Quick smoke test with synthetic readings simulating ~15 days of
    # warm weather (~20C average, well above the 4.5C base temperature)
    from datetime import timedelta

    synthetic_readings = []
    start = datetime.fromisoformat("2026-07-01T00:00:00+00:00")
    for hour in range(0, 24 * 15, 6):  # every 6 hours for 15 days
        synthetic_readings.append({
            "timestamp": (start + timedelta(hours=hour)).isoformat(),
            "temperature_celsius": 20.0,
        })

    result = get_phase_for_readings(synthetic_readings)
    print("Synthetic 15-day test (constant 20C):")
    print(result)
    # Expected: (20 - 4.5) * 15 = 232.5 GDD -> should land in Phase 2 (Vegetative)
