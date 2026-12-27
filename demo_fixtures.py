"""Reproducible, fictional field histories. No weather, Firebase, or real sensor calls."""
from datetime import datetime, timedelta, timezone
from digital_twin_model import build_field_status, classify_health
from crop_phase_model import get_phase_for_readings

SCENARIOS = ("mixed", "optimal", "drought", "heat", "recovery")
BASE = dict(soil_moisture_percent=40, soil_ph=6.5, nitrogen_ppm=55, phosphorus_ppm=30,
            potassium_ppm=185, temperature_celsius=20, humidity_percent=55, solar_radiation_wm2=650)
STAGES = ("Tillering", "Heading", "Ripening")


def scenario_reading(scenario, zone):
    if scenario not in SCENARIOS or zone not in range(1, 4):
        raise ValueError("Invalid preset")
    r = dict(BASE, sensor_id=f"sensor_{zone}", growth_stage=STAGES[zone - 1])
    if scenario == "mixed":
        if zone == 2:
            r.update(soil_moisture_percent=18, temperature_celsius=34, solar_radiation_wm2=800)
        elif zone == 3:
            r.update(soil_moisture_percent=58, humidity_percent=82, nitrogen_ppm=22)
    elif scenario == "drought":
        r.update(soil_moisture_percent=14 + zone, temperature_celsius=32 + zone, humidity_percent=30)
    elif scenario == "heat":
        r.update(temperature_celsius=34 + zone, humidity_percent=30, solar_radiation_wm2=950)
    elif scenario == "recovery":
        r.update(soil_moisture_percent=28 + zone, nitrogen_ppm=36 + zone, temperature_celsius=26, humidity_percent=60)
    return r


def snapshot(scenario):
    start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    statuses = []
    for zone, days in enumerate((15, 45, 70), start=1):
        reading = scenario_reading(scenario, zone)
        history = [{"timestamp": (start + timedelta(hours=hour)).isoformat(),
                    "temperature_celsius": reading["temperature_celsius"]}
                   for hour in range(0, days * 24 + 1, 6)]
        reading["timestamp"] = history[-1]["timestamp"]
        status = build_field_status(reading, get_phase_for_readings(history))
        status["timestamp"] = reading["timestamp"]
        statuses.append(status)
    avg = round(sum(s["health_score"] for s in statuses) / len(statuses), 1)
    return {"mode": "synthetic", "scenario": scenario, "statuses": statuses,
            "summary": {"average_health_score": avg, "field_classification": classify_health(avg),
                        "timestamp": max(s["timestamp"] for s in statuses), "sensor_count": 3}}
