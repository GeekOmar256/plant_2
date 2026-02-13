import json
import threading
import time
import logging
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request

from camera import Camera
from firebase_client import FirebaseClient
from analyzer import analyze_plant

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("plant-analyser")

app = Flask(__name__)

# ── Shared state ────────────────────────────────────────────
camera = Camera()
firebase = FirebaseClient()

latest_diagnosis = None
last_capture_time = None
capture_lock = threading.Lock()
scheduler_running = True


# ── Capture & Analysis ─────────────────────────────────────

def perform_capture():
    """Capture an image, analyse it, and upload results to Firebase."""
    global latest_diagnosis, last_capture_time

    image_bytes = camera.capture_image()
    if image_bytes is None:
        log.warning("No frame available from camera")
        return None

    log.info("Analysing captured image...")
    diagnosis = analyze_plant(image_bytes)

    log.info("Uploading image to Firebase Storage...")
    image_url = firebase.upload_image(image_bytes)

    diagnose_text = json.dumps(diagnosis, ensure_ascii=False)
    firebase.add_history(diagnose_text, image_url)
    log.info("Saved to history: %s", diagnosis.get("summary", ""))

    with capture_lock:
        latest_diagnosis = diagnosis
        last_capture_time = datetime.now().isoformat()

    return diagnosis


def scheduler_loop():
    """Background thread: periodically capture and analyse based on Firestore config."""
    global scheduler_running

    # Wait for camera to warm up
    time.sleep(3)

    while scheduler_running:
        try:
            config = firebase.get_config()
            period = int(config.get("period", 60))
            capturing = config.get("capturing", True)
        except Exception as e:
            log.error("Failed to read config: %s", e)
            period = 60
            capturing = True

        if capturing:
            try:
                perform_capture()
            except Exception as e:
                log.error("Capture cycle failed: %s", e)
        else:
            log.debug("Capturing is paused")

        # Sleep in small increments so we can stop quickly
        for _ in range(period):
            if not scheduler_running:
                break
            time.sleep(1)


# ── Flask Routes ────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    return Response(
        camera.generate_mjpeg(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/api/status")
def api_status():
    with capture_lock:
        return jsonify({
            "diagnosis": latest_diagnosis,
            "last_capture_time": last_capture_time,
        })


@app.route("/api/config", methods=["GET"])
def api_get_config():
    config = firebase.get_config()
    return jsonify(config)


@app.route("/api/config", methods=["POST"])
def api_update_config():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Missing request body"}), 400

    update = {}

    if "period" in data:
        period = int(data["period"])
        if period < 10:
            return jsonify({"error": "Period must be at least 10 seconds"}), 400
        update["period"] = period

    if "capturing" in data:
        update["capturing"] = bool(data["capturing"])

    if not update:
        return jsonify({"error": "No valid fields to update"}), 400

    firebase.update_config(update)
    return jsonify({"success": True, **update})


@app.route("/api/history")
def api_history():
    limit = request.args.get("limit", 20, type=int)
    history = firebase.get_history(limit=limit)
    # Parse the diagnose JSON string back to dict for each entry
    for entry in history:
        try:
            entry["diagnose"] = json.loads(entry["diagnose"])
        except (json.JSONDecodeError, TypeError):
            pass
    return jsonify(history)


@app.route("/api/capture", methods=["POST"])
def api_manual_capture():
    diagnosis = perform_capture()
    if diagnosis is None:
        return jsonify({"error": "Camera not available"}), 503
    return jsonify(diagnosis)


# ── Main ────────────────────────────────────────────────────

if __name__ == "__main__":
    camera.start()
    log.info("Camera started")

    scheduler_thread = threading.Thread(target=scheduler_loop, daemon=True)
    scheduler_thread.start()
    log.info("Capture scheduler started")

    log.info("Starting web server on http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, threaded=True)
