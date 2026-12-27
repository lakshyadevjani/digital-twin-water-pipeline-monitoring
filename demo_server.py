"""Public, read-only Flask application using the original Python field and GDD models."""
from pathlib import Path
from math import isfinite
from flask import Flask, jsonify, request, send_from_directory
from demo_fixtures import SCENARIOS, snapshot
from digital_twin_model import build_field_status, READING_FIELDS, GROWTH_STAGES

ROOT = Path(__file__).resolve().parent


def create_app(operator_snapshot=None):
    # Render imports module-level app below; its public app never accepts a cloud adapter.
    app = Flask(__name__, static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=2048)

    @app.after_request
    def secure(response):
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        })
        return response

    @app.get("/")
    @app.get("/dashboard.html")
    def dashboard():
        return send_from_directory(ROOT, "dashboard.html")

    @app.get("/assets/<name>")
    def assets(name):
        if name not in ("dashboard.css", "dashboard.js"):
            return jsonify(error="Not found"), 404
        return send_from_directory(ROOT / "assets", name)

    if operator_snapshot is not None:
        app.config["TRUSTED_HOSTS"] = ["localhost", "127.0.0.1"]

    @app.post("/api/what-if")
    def what_if():
        r = request.get_json(silent=True)
        if not isinstance(r, dict) or set(r) != set(READING_FIELDS) | {"growth_stage"}:
            return jsonify(error="Only the eight simulated numeric inputs and a growth stage are accepted"), 400
        if r["growth_stage"] not in GROWTH_STAGES:
            return jsonify(error="Unknown growth stage"), 400
        for key, (low, high) in READING_FIELDS.items():
            v = r[key]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not low <= v <= high or not isfinite(v):
                return jsonify(error="Out-of-bounds or invalid reading"), 400
        output = build_field_status(dict(r, sensor_id="what_if"))
        return jsonify({key: output[key] for key in ("health_score", "health_classification", "sub_scores", "stress_flags")})

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/snapshot")
    def field_snapshot():
        if set(request.args) - {"scenario"} or len(request.args.getlist("scenario")) > 1:
            return jsonify(error="Invalid query"), 400
        scenario = request.args.get("scenario", "mixed")
        if scenario not in SCENARIOS:
            return jsonify(error="Unknown scenario"), 400
        if operator_snapshot is not None:
            try:
                return jsonify(operator_snapshot())
            except Exception:
                return jsonify(error="Local Firestore read failed; check credentials and authorized database configuration."), 503
        return jsonify(snapshot(scenario))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
