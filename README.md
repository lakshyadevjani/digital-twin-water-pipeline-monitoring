# Wheat Farming Digital Twin

An educational cloud/IoT digital twin developed for a wheat-field monitoring project. Despite the legacy repository name, the source models wheat farming, not a water pipeline.

## Explore the standalone dashboard

[Open the live wheat-field dashboard](https://lakshya-wheat-twin.onrender.com/). Free hosting may take time to wake up.

The hosted configuration in `render.yaml` runs the real Python scoring and growing-degree-day (GDD) models through a small Flask/Gunicorn service. It uses fixed fictional inputs only, with no Firebase, weather service, credentials, real sensors, or persistence.

```sh
python -m venv .venv
# Activate .venv for your shell.
python -m pip install -r requirements.txt
python demo_server.py
```

Visit http://127.0.0.1:8000. Explore five field presets, inspect the three sensor zones and the original stress rules, load a zone's raw readings into the what-if simulator, change the eight sensor sliders, reset them, and explore all four GDD phases. What-if sliders show the original browser preview immediately and verify settled numeric inputs using the Python model. No readings are stored by the public API.

## How it works

- `digital_twin_model.py`: original weighted field-condition score using moisture (25%), NPK (25%), temperature (20%), humidity (15%), and solar radiation (15%). Soil pH is preserved as its original stress flag, not a separately weighted input. Missing or invalid fields are excluded and the available weights are renormalized. Classification bands are prototype labels, not validated agronomic advice.
- `crop_phase_model.py`: simplified degree-hours above a 4.5°C base, converted into accumulated degree-days; the original 150 / 600 / 1000 / 1600 GDD boundaries are preserved. Timestamps are normalized before accumulation. Phase and stage-height illustrations are not calibrated crop predictions.
- `demo_fixtures.py`: reproducible fictional zone histories and five scenario presets computed by those two original Python models.
- `dashboard.html` and `assets/`: the original dashboard, hardened and extended with real zone loading, scenario selection, reset, accessible controls, and same-origin model requests.
- `demo_server.py`: public read-only snapshot and bounded, stateless numeric what-if API. Explicit asset routes, CSP, no CORS, no Firebase integration, no arbitrary text or field uploads.
- `sensor_simulator.py`, `generate_random_dataset.py`, `digital_twin_model.py` and `operator_server.py`: optional local Firestore collection/writes and weather metadata; all cloud connections now require explicit invocation and a private credentials path.

## Optional authorized local Firebase workflow

Install local integrations separately: `python -m pip install -r requirements-local.txt`.

Set `GOOGLE_APPLICATION_CREDENTIALS` to the path of your own authorized service-account JSON file **outside this repository**. Do not commit credentials or expose the local server to the Internet. Configure and review Firebase access rules and any required composite index before running commands. These commands may create cloud records and use quota; only run against your own intended test project.

- `python sensor_simulator.py`: original three-zone simulated IoT data stream, with optional Open-Meteo current-weather metadata (separate from scored simulated sensor values).
- `python generate_random_dataset.py`: original basic historical synthetic dataset upload.
- `python digital_twin_model.py`: read sensor history, compute field states and write Firestore status/summary documents.
- `python operator_server.py`: localhost-only read-only dashboard; fetches authorized sensor history server-side, never via unrestricted browser Firebase access.

These local cloud integrations are retained but are not connected or end-to-end tested by public CI. The public deployment uses only the synthetic fixtures and stateless numeric what-if API, and should not be treated as a production farm, weather feed, or agriculture recommendation system.

## Automated checks

```sh
python test_cases.py
python test_crop_phase.py
python -m unittest -v test_hosted
node --check assets/dashboard.js
```

The first two suites preserve all 13 original model cases. The hosted regression suite covers deterministic scenarios, original-model outputs, raw values, invalid input, timestamp/GDD handling, public asset and mutation isolation, security headers, and import safety. GitHub Actions runs these checks without contacting external services.
