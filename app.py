from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from palette_engine import (
    MAX_UPLOAD_BYTES,
    PaletteInputError,
    analyze_image,
    safe_display_name,
)

ROOT = Path(__file__).resolve().parent
SAMPLE_DIR = ROOT / "static" / "samples"
SAMPLES = {
    "ember-ridge": {
        "id": "ember-ridge",
        "name": "Ember Ridge",
        "filename": "ember-ridge.png",
    },
    "lunar-bloom": {
        "id": "lunar-bloom",
        "name": "Lunar Bloom",
        "filename": "lunar-bloom.png",
    },
    "tidal-cove": {
        "id": "tidal-cove",
        "name": "Tidal Cove",
        "filename": "tidal-cove.png",
    },
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + 256 * 1024


@app.get("/")
def home() -> str:
    return render_template("index.html")


@app.get("/api/health")
def health() -> Any:
    return jsonify({"status": "ok", "engine": "scikit-learn KMeans"})


@app.get("/api/samples")
def samples() -> Any:
    return jsonify(
        [
            {
                **sample,
                "url": f"/static/samples/{sample['filename']}",
            }
            for sample in SAMPLES.values()
        ]
    )


@app.post("/api/palette")
def create_palette() -> Any:
    form_count = request.form.get("k")
    payload = request.get_json(silent=True) if request.is_json else None
    if form_count is None and isinstance(payload, dict):
        form_count = payload.get("k", 5)
    if form_count is None:
        form_count = 5
    try:
        if isinstance(form_count, bool) or not (
            isinstance(form_count, int)
            or isinstance(form_count, str) and form_count.strip().isdecimal()
        ):
            raise ValueError
        count = int(form_count)
    except (TypeError, ValueError):
        return jsonify({"error": "Choose a whole number from 3 to 8."}), 400

    uploaded = request.files.get("image")
    sample_id = request.form.get("sample_id")
    if sample_id is None and isinstance(payload, dict):
        sample_id = payload.get("sample_id")

    if uploaded is not None and sample_id:
        return jsonify({"error": "Choose an upload or a sample, not both."}), 400
    if uploaded is not None:
        if not uploaded.filename:
            return jsonify({"error": "Choose an image file to upload."}), 400
        image_bytes = uploaded.read(MAX_UPLOAD_BYTES + 1)
        source = {
            "kind": "upload",
            "id": "upload",
            "name": safe_display_name(uploaded.filename),
        }
    elif sample_id:
        sample = SAMPLES.get(str(sample_id))
        if sample is None:
            return jsonify({"error": "That sample image is not available."}), 400
        try:
            image_bytes = (SAMPLE_DIR / sample["filename"]).read_bytes()
        except OSError:
            app.logger.exception("Bundled sample image could not be read.")
            return jsonify({"error": "A bundled sample image is unavailable."}), 500
        source = {"kind": "sample", "id": sample["id"], "name": sample["name"]}
    else:
        return jsonify({"error": "Choose a bundled sample or upload an image."}), 400

    try:
        result = analyze_image(image_bytes, count, source)
    except PaletteInputError as exc:
        return jsonify({"error": str(exc)}), 400

    response = jsonify(result.to_dict())
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(_error: RequestEntityTooLarge) -> Any:
    return jsonify({"error": "Choose an image under 10 MB."}), 413


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False)
