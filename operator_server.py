"""Optional trusted-local Firestore dashboard. Never use as a public web service."""
from digital_twin_model import (NUMBER_OF_SENSORS, get_sensor_history, normalize_reading,
                                build_field_status, classify_health)
from crop_phase_model import get_phase_for_readings
from cloud_access import connect_firestore
from demo_server import create_app


def make_snapshot(db):
    statuses = []
    for zone in range(1, NUMBER_OF_SENSORS + 1):
        history = [normalize_reading(r) for r in get_sensor_history(db, zone)]
        history = [r for r in history if isinstance(r["timestamp"], str)]
        if not history:
            continue
        history.sort(key=lambda r: r["timestamp"])
        phase_history = [r for r in history if "temperature_celsius" in r]
        phase = get_phase_for_readings(phase_history) if len(phase_history) >= 2 else None
        statuses.append(build_field_status(history[-1], phase))
    if not statuses:
        return {"mode": "operator", "statuses": [], "summary": None}
    avg = round(sum(s["health_score"] for s in statuses) / len(statuses), 1)
    return {"mode": "operator", "statuses": statuses,
            "summary": {"average_health_score": avg, "field_classification": classify_health(avg),
                        "sensor_count": len(statuses), "timestamp": max(s["timestamp"] for s in statuses)}}


if __name__ == "__main__":
    db = connect_firestore()
    create_app(lambda: make_snapshot(db)).run(host="127.0.0.1", port=8000)
