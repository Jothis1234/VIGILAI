"""
SleepAI - Main Routes (Home, Dashboard, About, Health, Setup)
"""
from flask import Blueprint, render_template, jsonify, request, redirect, url_for
from utils.database import db_manager
from ai_engine.video_stream import stream_manager
from utils.setup_helper import (
    is_setup_completed,
    get_saved_storage_path,
    browse_folder_dialog,
    complete_setup
)

main_bp = Blueprint("main_bp", __name__)

@main_bp.route("/")
def index():
    """Module 1: Professional Landing Page (or Setup Wizard if first run)."""
    if not is_setup_completed():
        return redirect(url_for("main_bp.setup_page"))
    return render_template("index.html")

@main_bp.route("/setup")
def setup_page():
    """First-Time Setup & Installation Wizard."""
    default_path = get_saved_storage_path()
    return render_template("setup.html", default_storage_path=default_path)

@main_bp.route("/api/setup/browse", methods=["GET", "POST"])
def api_browse_folder():
    """Opens a native Windows FolderBrowserDialog to select directory."""
    chosen = browse_folder_dialog()
    return jsonify({"success": bool(chosen), "path": chosen or get_saved_storage_path()})

@main_bp.route("/api/setup/complete", methods=["POST"])
def api_complete_setup():
    """Saves storage path, creates desktop shortcut, and completes setup."""
    data = request.get_json(silent=True) or {}
    storage_path = data.get("storage_path") or get_saved_storage_path()
    create_shortcut = bool(data.get("create_shortcut", True))

    config_result = complete_setup(storage_path, create_shortcut=create_shortcut)
    db_manager.reinit_storage()
    return jsonify({
        "success": True,
        "message": "Setup completed successfully",
        "redirect": "/",
        "config": config_result
    })

@main_bp.route("/dashboard")
def dashboard():
    """Module 5: Analytics & Telemetry Dashboard."""
    return render_template("dashboard.html")

@main_bp.route("/about")
def about():
    """About the BCA Final Year AI Research Project."""
    return render_template("about.html")

@main_bp.route("/api/system_info")
def system_info():
    """Returns runtime diagnostic and component health statuses."""
    db_status = db_manager.check_status()
    return jsonify({
        "status": "online",
        "system_name": "AI-Based Sleep and Drowsiness Detection System",
        "version": "1.0.0 (BCA Final Year Edition)",
        "database": db_status,
        "ai_engine": {
            "mediapipe": stream_manager.face_detector.detector is not None,
            "model": "MediaPipe Face Landmarker (468/478 points)",
            "camera_available": stream_manager.camera_available
        },
        "session_active": stream_manager.is_monitoring
    })
