"""Offline regression and API isolation tests; requires no credentials."""
import importlib
import unittest
from demo_server import app
from demo_fixtures import SCENARIOS, BASE, snapshot, scenario_reading
from digital_twin_model import build_field_status
from crop_phase_model import compute_cumulative_gdd, classify_phase


class PublicModelTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_all_snapshots_deterministic_and_complete(self):
        for case in SCENARIOS:
            a = snapshot(case)
            self.assertEqual(a, snapshot(case))
            self.assertEqual(len(a["statuses"]), 3)
            self.assertTrue(all(s["complete_reading"] for s in a["statuses"]))
            self.assertEqual(a["summary"]["average_health_score"], round(sum(s["health_score"] for s in a["statuses"])/3, 1))

    def test_presets_change_model_output(self):
        self.assertEqual(snapshot("optimal")["summary"]["average_health_score"], 100.0)
        self.assertLess(snapshot("drought")["summary"]["average_health_score"], snapshot("recovery")["summary"]["average_health_score"])
        self.assertTrue(any("Drought stress" in f for f in snapshot("drought")["statuses"][1]["stress_flags"]))

    def test_public_snapshot_uses_original_models(self):
        data = self.client.get("/api/snapshot?scenario=mixed").get_json()
        self.assertEqual(data["mode"], "synthetic")
        self.assertEqual(data, snapshot("mixed"))
        for zone, status in enumerate(data["statuses"], 1):
            self.assertEqual(status["health_score"], build_field_status(scenario_reading("mixed", zone))["health_score"])
            self.assertIn("cumulative_gdd", status)

    def test_unknown_preset_and_query_rejected(self):
        for query in ["scenario=unknown", "scenario=mixed&scenario=heat", "secret=abc"]:
            self.assertEqual(self.client.get("/api/snapshot?" + query).status_code, 400)

    def test_what_if_returns_original_python_output(self):
        r = dict(BASE, growth_stage="Heading", soil_moisture_percent=18, temperature_celsius=34)
        expected = build_field_status(dict(r, sensor_id="what_if"))
        result = self.client.post("/api/what-if", json=r)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json(), {k: expected[k] for k in ("health_score","health_classification","sub_scores","stress_flags")})

    def test_what_if_rejects_malformed_inputs(self):
        r = dict(BASE, growth_stage="Heading")
        for bad in [dict(r, temperature_celsius=True),dict(r, soil_moisture_percent=-1),dict(r, nitrogen_ppm="20"),dict(r, growth_stage="<svg>"),dict(r, email="x"),None,[]]:
            self.assertEqual(self.client.post("/api/what-if", json=bad).status_code, 400)
        self.assertEqual(self.client.post("/api/what-if",data="x"*3000,content_type="application/json").status_code,413)

    def test_public_rejects_private_paths_and_mutations(self):
        for path in ["/api/admin", "/assets/../cloud_access.py","/cloud_access.py","/service-account.json","/operator_server.py"]:
            self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.client.post("/api/snapshot",json={}).status_code,405)

    def test_assets_headers_and_health(self):
        with self.client.get("/") as response:
            self.assertEqual(response.status_code,200)
            self.assertIn("script-src 'self'",response.headers["Content-Security-Policy"])
            self.assertIn(b"/assets/dashboard.js",response.data)
        for path in ["/assets/dashboard.js","/assets/dashboard.css","/health"]:
            with self.client.get(path) as response:
                self.assertEqual(response.status_code,200)

    def test_imports_never_connect(self):
        for module in ("cloud_access", "sensor_simulator", "generate_random_dataset", "operator_server"):
            self.assertIsNotNone(importlib.import_module(module))

    def test_missing_invalid_fields_are_not_measured(self):
        r = build_field_status({"sensor_id":"sensor_test","soil_moisture_percent":40,"soil_ph":float("nan"),"humidity_percent":True})
        self.assertFalse(r["complete_reading"])
        self.assertEqual(r["sub_scores"], {"moisture":100})
        self.assertNotIn("soil_ph",r["sensor_values"])

    def test_gdd_mixed_timezone_order_and_invalid_reading(self):
        history=[{"timestamp":"2026-07-02T01:00:00+01:00","temperature_celsius":20},
                 {"timestamp":"2026-07-01T00:00:00","temperature_celsius":20},
                 {"timestamp":"malformed","temperature_celsius":20}]
        self.assertEqual(compute_cumulative_gdd(history),15.5)
        for value in [0,149.9,150,599.9,600,999.9,1000,1600]:
            self.assertIn(classify_phase(value)["phase_number"],range(1,5))
        for value in [-1,float("nan")]:
            with self.assertRaises(ValueError): classify_phase(value)

    def test_ph_flag_preserves_original_weighting(self):
        r = build_field_status(dict(BASE, sensor_id="test", growth_stage="Heading", soil_ph=5.2))
        self.assertEqual(r["health_score"],100)
        self.assertTrue(any("acidic" in f for f in r["stress_flags"]))


if __name__=="__main__":
    unittest.main()
