"""
SleepAI - Session Reports & Historical Analytics Routes
Provides full CRUD capabilities for MySQL monitoring session logs and telemetry events.
"""
from flask import Blueprint, render_template, request, jsonify, Response
import io
import csv
import json
from utils.database import db_manager

report_bp = Blueprint("report_bp", __name__)

@report_bp.route("/reports")
def reports_list_page():
    """Module 6: Session Reports Listing Page."""
    sessions = db_manager.get_all_sessions(limit=50)
    return render_template("reports.html", sessions=sessions)

@report_bp.route("/reports/<int:session_id>")
def session_detail_page(session_id):
    """Detailed view for an individual monitoring session."""
    session = db_manager.get_session_by_id(session_id)
    if not session:
        return render_template("reports.html", error=f"Session #{session_id} not found"), 404
    
    events = db_manager.get_session_events(session_id)
    return render_template("session_detail.html", session=session, events=events)

@report_bp.route("/api/reports/list")
def api_reports_list():
    """Returns JSON list of sessions."""
    sessions = db_manager.get_all_sessions(limit=100)
    return jsonify({"success": True, "sessions": sessions})

@report_bp.route("/api/reports/<int:session_id>")
def api_session_detail(session_id):
    """Returns single session data and associated detection events."""
    session = db_manager.get_session_by_id(session_id)
    if not session:
        return jsonify({"success": False, "message": "Session not found"}), 404
    
    events = db_manager.get_session_events(session_id)
    return jsonify({
        "success": True,
        "session": session,
        "events": events
    })

@report_bp.route("/api/reports/<int:session_id>/delete", methods=["POST", "DELETE"])
def api_delete_session(session_id):
    """Deletes a session and its associated detection events."""
    success = db_manager.delete_session(session_id)
    if success:
        return jsonify({"success": True, "message": f"Session #{session_id} deleted successfully"})
    else:
        return jsonify({"success": False, "message": "Failed to delete session"}), 500

@report_bp.route("/api/reports/<int:session_id>/export")
def api_export_session(session_id):
    """Exports session telemetry events to downloadable CSV format."""
    session = db_manager.get_session_by_id(session_id)
    if not session:
        return jsonify({"error": "Session not found"}), 404

    events = db_manager.get_session_events(session_id)
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Event ID", "Session ID", "Event Type", "Severity", "EAR Value", "MAR Value", "Head Pitch", "Head Roll", "Drowsiness Score", "Timestamp", "Details"])
    
    for ev in events:
        writer.writerow([
            ev.get("id"),
            ev.get("session_id"),
            ev.get("event_type"),
            ev.get("severity"),
            ev.get("ear_value"),
            ev.get("mar_value"),
            ev.get("head_pitch"),
            ev.get("head_roll"),
            ev.get("drowsiness_score"),
            ev.get("timestamp"),
            ev.get("details")
        ])

    csv_data = output.getvalue()
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=sleepai_session_{session_id}_report.csv"}
    )

@report_bp.route("/api/analytics/summary")
def api_analytics_summary():
    """Provides aggregated analytics data for Chart.js dashboards."""
    summary = db_manager.get_analytics_summary()
    return jsonify(summary)
