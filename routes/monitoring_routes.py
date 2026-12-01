"""
SleepAI - Live Monitoring Routes
Handles video feed streaming, session lifecycle, telemetry API, and client webcam processing.
"""
import time
import base64
import cv2
import numpy as np
from flask import Blueprint, render_template, Response, request, jsonify
from ai_engine.video_stream import stream_manager
from utils.alerts import alert_manager
from config import Config

monitoring_bp = Blueprint("monitoring_bp", __name__)


def _to_native_json(obj):
    """Recursively converts NumPy scalars/arrays to native Python primitives for safe JSON encoding."""
    if isinstance(obj, dict):
        return {str(k): _to_native_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_native_json(v) for v in obj]
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj


@monitoring_bp.route("/monitoring")
def monitoring_page():
    """Module 2: Live Webcam Monitoring Interface."""
    return render_template("monitoring.html", config=Config)


@monitoring_bp.route("/video_feed")
def video_feed():
    """Direct OpenCV Video Streaming Endpoint."""
    return Response(
        stream_manager.generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@monitoring_bp.route("/api/monitoring/camera_mode", methods=["POST"])
def set_camera_mode():
    """Synchronizes camera source mode ('direct' vs 'browser') cleanly."""
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "direct")
    stream_manager.set_camera_mode(mode)
    return jsonify({"success": True, "mode": stream_manager.camera_mode})


@monitoring_bp.route("/api/monitoring/start", methods=["POST"])
def start_session():
    """Initializes a new monitoring session."""
    data = request.get_json(silent=True) or {}
    session_name = data.get("session_name", "Live Monitoring Session")
    session_id = stream_manager.start_monitoring(session_name=session_name)
    return jsonify({
        "success": True,
        "session_id": int(session_id) if session_id is not None else None,
        "message": f"Session #{session_id} initialized and recording",
    })


@monitoring_bp.route("/api/monitoring/stop", methods=["POST"])
def stop_session():
    """Concludes active monitoring session and saves summary statistics to database."""
    summary = stream_manager.stop_monitoring()
    if summary:
        return jsonify({
            "success": True,
            "summary": _to_native_json(summary),
            "message": "Session successfully completed and saved",
        })
    else:
        return jsonify({
            "success": False,
            "message": "No active session was running",
        }), 400


@monitoring_bp.route("/api/monitoring/status")
def monitoring_status():
    """Returns real-time telemetry, facial metrics, and alert statuses."""
    telemetry = _to_native_json(dict(stream_manager.latest_telemetry))
    return jsonify(telemetry)


@monitoring_bp.route("/api/monitoring/toggle_mute", methods=["POST"])
def toggle_mute():
    """Toggles alarm audio mute state."""
    new_state = bool(alert_manager.toggle_mute())
    stream_manager.latest_telemetry["alert_muted"] = new_state
    return jsonify({
        "muted": new_state,
        "message": "Alarm Muted" if new_state else "Alarm Unmuted",
    })


@monitoring_bp.route("/api/monitoring/test_alarm", methods=["POST"])
def test_alarm():
    """Fires a high-penetration 3s test siren to verify speaker output over background noise."""
    alert_manager.trigger_test_alarm(duration=3.0)
    return jsonify({"success": True, "message": "Test siren triggered for 3 seconds"})


@monitoring_bp.route("/api/monitoring/dismiss_alert", methods=["POST"])
def dismiss_alert():
    """Forces immediate silence of any active sleep alarm and resets eye closure counter."""
    alert_manager.clear_alert(force=True)
    alert_manager.snooze_until = time.time() + 5.5
    stream_manager.acknowledge_sleep_alarm()
    return jsonify({"success": True, "message": "Alarm silenced and dismissed"})


@monitoring_bp.route("/api/monitoring/thresholds", methods=["GET", "POST"])
def thresholds_endpoint():
    """Inspects or fine-tunes AI detection thresholds dynamically."""
    if request.method == "POST":
        data = request.get_json() or {}
        if "ear_threshold" in data:
            Config.EAR_THRESHOLD = float(data["ear_threshold"])
            stream_manager.eye_detector.ear_threshold = Config.EAR_THRESHOLD
        if "consecutive_frames" in data:
            Config.CONSECUTIVE_FRAMES_CLOSED = int(data["consecutive_frames"])
            stream_manager.eye_detector.consecutive_frames_threshold = Config.CONSECUTIVE_FRAMES_CLOSED
        if "mar_threshold" in data:
            Config.MAR_YAWN_THRESHOLD = float(data["mar_threshold"])
            stream_manager.yawn_detector.mar_threshold = Config.MAR_YAWN_THRESHOLD
        if "pitch_threshold" in data:
            Config.HEAD_PITCH_DROOP_THRESHOLD = float(data["pitch_threshold"])
            stream_manager.head_pose.pitch_threshold = Config.HEAD_PITCH_DROOP_THRESHOLD
        if "sleep_alarm_duration" in data:
            Config.SLEEP_ALARM_DURATION = float(data["sleep_alarm_duration"])
            alert_manager.alarm_duration = Config.SLEEP_ALARM_DURATION
        if "eyes_not_detected_timeout" in data:
            Config.EYES_NOT_DETECTED_TIMEOUT = float(data["eyes_not_detected_timeout"])
            stream_manager.eye_detector.eyes_not_detected_timeout = Config.EYES_NOT_DETECTED_TIMEOUT

        return jsonify({"success": True, "message": "Thresholds updated successfully"})

    return jsonify({
        "ear_threshold": float(Config.EAR_THRESHOLD),
        "consecutive_frames_closed": int(Config.CONSECUTIVE_FRAMES_CLOSED),
        "mar_threshold": float(Config.MAR_YAWN_THRESHOLD),
        "head_pitch_droop_threshold": float(Config.HEAD_PITCH_DROOP_THRESHOLD),
        "sleep_alarm_duration": float(Config.SLEEP_ALARM_DURATION),
        "eyes_not_detected_timeout": float(Config.EYES_NOT_DETECTED_TIMEOUT),
    })


@monitoring_bp.route("/api/process_frame", methods=["POST"])
def process_frame():
    """
    Browser WebCam Frame Processor:
    Enables zero-hardware-lock webcam monitoring through HTML5 getUserMedia canvas.
    """
    data = request.get_json(silent=True) or {}
    image_b64 = data.get("image")
    if not image_b64:
        return jsonify({"error": "No image provided"}), 400

    try:
        if "base64," in image_b64:
            image_b64 = image_b64.split("base64,")[1]

        image_bytes = base64.b64decode(image_b64)
        np_arr = np.frombuffer(image_bytes, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

        if frame is None:
            return jsonify({"error": "Frame decoding failed"}), 400

        annotated_frame = stream_manager.process_frame(frame)
        _, buffer = cv2.imencode(".jpg", annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        encoded_img = base64.b64encode(buffer).decode("utf-8")

        return jsonify({
            "success": True,
            "annotated_image": f"data:image/jpeg;base64,{encoded_img}",
            "telemetry": _to_native_json(dict(stream_manager.latest_telemetry)),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
