"""
Wheat Farming Digital Twin - Crop Phase Model Test Cases
-------------------------------------------------------------
Standalone test cases validating the Growing Degree Day (GDD)
accumulation and 4-phase classification logic. Run with:
    python test_crop_phase.py
"""

from datetime import datetime, timedelta
from crop_phase_model import compute_cumulative_gdd, classify_phase, BASE_TEMP_C


def make_readings(days, avg_temp, interval_hours=6):
    """Build a synthetic, evenly-spaced reading history at a constant
    average temperature, spanning the given number of days."""
    readings = []
    start = datetime.fromisoformat("2026-07-01T00:00:00+00:00")
    hours_total = days * 24
    hour = 0
    while hour <= hours_total:
        readings.append({
            "timestamp": (start + timedelta(hours=hour)).isoformat(),
            "temperature_celsius": avg_temp,
        })
        hour += interval_hours
    return readings


def run_tests():
    passed = 0
    failed = 0

    cases = [
        {
            "label": "PC1 - Just emerged (2 days at 20C)",
            "readings": make_readings(2, 20),
            "expected_phase": 1,
        },
        {
            "label": "PC2 - Two weeks warm weather -> vegetative growth",
            "readings": make_readings(15, 20),
            "expected_phase": 2,
        },
        {
            "label": "PC3 - Six weeks warm weather -> reproductive stage",
            "readings": make_readings(45, 20),
            "expected_phase": 3,
        },
        {
            "label": "PC4 - Ten weeks warm weather -> grain filling/maturation",
            "readings": make_readings(70, 20),
            "expected_phase": 4,
        },
        {
            "label": "PC5 - Cold weather (below base temp) -> minimal accumulation",
            "readings": make_readings(15, 3),  # below BASE_TEMP_C = 4.5
            "expected_phase": 1,
        },
        {
            "label": "PC6 - Single reading (insufficient data) -> zero GDD",
            "readings": make_readings(0, 20, interval_hours=1)[:1],
            "expected_phase": 1,
        },
    ]

    print(f"Running crop phase model test cases (base temperature = {BASE_TEMP_C}C)...\n")

    for case in cases:
        gdd = compute_cumulative_gdd(case["readings"])
        result = classify_phase(gdd)
        ok = result["phase_number"] == case["expected_phase"]
        passed += ok
        failed += not ok

        print(f"{case['label']}")
        print(f"  Cumulative GDD: {gdd}")
        print(f"  Phase: {result['phase_number']} - {result['phase_name']} "
              f"({result['progress_in_phase_percent']}% through phase)")
        print(f"  Result: {'PASS' if ok else 'FAIL'}")
        print()

    print("=" * 50)
    print(f"TOTAL: {passed} passed, {failed} failed out of {len(cases)} test cases")
    print("=" * 50)
    if failed:
        raise AssertionError(f"{failed} model cases failed")


if __name__ == "__main__":
    run_tests()
