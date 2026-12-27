"""
Wheat Farming Digital Twin - Model Test Cases
-------------------------------------------------
Standalone test cases for the Digital Twin scoring model. These do NOT
require Firestore or any cloud connection - they feed hand-crafted
sensor readings directly into the model logic and check that the
output (stress flags, health classification) matches what we'd
expect. This is the documented "test cases" deliverable required by
the project brief.

Run with:
    python test_cases.py
"""

from digital_twin_model import build_field_status, classify_health

# Each test case: a label, a synthetic reading, and what we expect to see
# in the output (a keyword that should appear in the flags, and/or an
# expected health classification).

TEST_CASES = [
    {
        "label": "TC1 - All parameters optimal",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Tillering",
            "soil_moisture_percent": 40,
            "soil_ph": 6.5,
            "nitrogen_ppm": 55,
            "phosphorus_ppm": 30,
            "potassium_ppm": 185,
            "temperature_celsius": 20,
            "humidity_percent": 55,
            "solar_radiation_wm2": 650,
        },
        "expect_flag_contains": "healthy",
        "expect_classification": "Healthy",
    },
    {
        "label": "TC2 - Severe drought stress",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Booting",
            "soil_moisture_percent": 15,
            "soil_ph": 6.5,
            "nitrogen_ppm": 55,
            "phosphorus_ppm": 30,
            "potassium_ppm": 185,
            "temperature_celsius": 22,
            "humidity_percent": 55,
            "solar_radiation_wm2": 650,
        },
        "expect_flag_contains": "Drought stress",
        "expect_classification": None,  # not asserted for this case
    },
    {
        "label": "TC3 - NPK deficiency across all three nutrients",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Stem extension",
            "soil_moisture_percent": 40,
            "soil_ph": 6.5,
            "nitrogen_ppm": 20,
            "phosphorus_ppm": 10,
            "potassium_ppm": 90,
            "temperature_celsius": 20,
            "humidity_percent": 55,
            "solar_radiation_wm2": 650,
        },
        "expect_flag_contains": "Nitrogen deficiency",
        "expect_classification": None,
    },
    {
        "label": "TC4 - Heat stress during grain-fill sensitive stage (Heading)",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Heading",
            "soil_moisture_percent": 40,
            "soil_ph": 6.5,
            "nitrogen_ppm": 55,
            "phosphorus_ppm": 30,
            "potassium_ppm": 185,
            "temperature_celsius": 34,
            "humidity_percent": 55,
            "solar_radiation_wm2": 650,
        },
        "expect_flag_contains": "Heat stress risk during Heading",
        "expect_classification": None,
    },
    {
        "label": "TC5 - High humidity fungal disease risk",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Seedling",
            "soil_moisture_percent": 40,
            "soil_ph": 6.5,
            "nitrogen_ppm": 55,
            "phosphorus_ppm": 30,
            "potassium_ppm": 185,
            "temperature_celsius": 20,
            "humidity_percent": 82,
            "solar_radiation_wm2": 650,
        },
        "expect_flag_contains": "fungal disease risk",
        "expect_classification": None,
    },
    {
        "label": "TC6 - Multiple compounding stresses (critical field state)",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Ripening",
            "soil_moisture_percent": 16,
            "soil_ph": 5.2,
            "nitrogen_ppm": 18,
            "phosphorus_ppm": 9,
            "potassium_ppm": 95,
            "temperature_celsius": 36,
            "humidity_percent": 80,
            "solar_radiation_wm2": 120,
        },
        "expect_flag_contains": "Drought stress",
        "expect_classification": "Critical",
    },
    {
        "label": "TC7 - Waterlogging risk",
        "reading": {
            "sensor_id": "sensor_test",
            "timestamp": "2026-07-09T10:00:00+00:00",
            "growth_stage": "Germination",
            "soil_moisture_percent": 60,
            "soil_ph": 6.5,
            "nitrogen_ppm": 55,
            "phosphorus_ppm": 30,
            "potassium_ppm": 185,
            "temperature_celsius": 20,
            "humidity_percent": 55,
            "solar_radiation_wm2": 650,
        },
        "expect_flag_contains": "Waterlogging",
        "expect_classification": None,
    },
]


def run_tests():
    passed = 0
    failed = 0

    print("Running Digital Twin model test cases...\n")

    for case in TEST_CASES:
        status = build_field_status(case["reading"])
        flags_text = " | ".join(status["stress_flags"])

        flag_ok = case["expect_flag_contains"].lower() in flags_text.lower()
        class_ok = (
            case["expect_classification"] is None
            or status["health_classification"] == case["expect_classification"]
        )

        result_ok = flag_ok and class_ok
        passed += result_ok
        failed += not result_ok

        print(f"{case['label']}")
        print(f"  Health score: {status['health_score']}/100 ({status['health_classification']})")
        print(f"  Flags: {flags_text}")
        print(f"  Result: {'PASS' if result_ok else 'FAIL'}")
        print()

    print("=" * 50)
    print(f"TOTAL: {passed} passed, {failed} failed out of {len(TEST_CASES)} test cases")
    print("=" * 50)
    if failed:
        raise AssertionError(f"{failed} model cases failed")


if __name__ == "__main__":
    run_tests()
