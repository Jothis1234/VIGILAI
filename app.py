"""
AI-Based Sleep and Drowsiness Detection System
Main Application Entrypoint
"""
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from flask import Flask, render_template
from config import Config
from routes.main_routes import main_bp
from routes.monitoring_routes import monitoring_bp
from routes.report_routes import report_bp
from utils.database import db_manager

def create_app():
    app = Flask(
        __name__,
        template_folder=Config.TEMPLATE_FOLDER,
        static_folder=Config.STATIC_FOLDER
    )
    app.config.from_object(Config)

    # Register Blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(monitoring_bp)
    app.register_blueprint(report_bp)

    # Custom Jinja Template Filters
    @app.template_filter("format_duration")
    def format_duration(seconds):
        if not seconds:
            return "0s"
        seconds = int(seconds)
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}h {minutes}m {secs}s"
        elif minutes > 0:
            return f"{minutes}m {secs}s"
        else:
            return f"{secs}s"

    @app.template_filter("round_score")
    def round_score(val):
        try:
            return f"{float(val):.1f}%"
        except (ValueError, TypeError):
            return "0.0%"

    # Error Handlers
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        return render_template("500.html", error=str(e)), 500

    return app

app = create_app()

if __name__ == "__main__":
    print("=" * 65)
    print(" AI-BASED SLEEP AND DROWSINESS DETECTION SYSTEM ")
    print(" BCA Final Year Project - AI & Computer Vision Edition")
    print(f" Database Target: MySQL ({Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME})")
    print(f" Active DB Engine: {db_manager.engine_type.upper()}")
    print(f" Web Interface: http://127.0.0.1:{Config.PORT}")
    print("=" * 65)

    # Automatically open default browser without user needing to click or type any URL
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not Config.DEBUG:
        import threading
        import webbrowser
        import socket

        def auto_open_browser():
            import time
            # Wait until Flask server is fully bound and accepting connections
            for _ in range(40):
                try:
                    with socket.create_connection(("127.0.0.1", Config.PORT), timeout=0.3):
                        time.sleep(0.3)
                        webbrowser.open(f"http://127.0.0.1:{Config.PORT}")
                        return
                except (OSError, ConnectionRefusedError):
                    time.sleep(0.2)
            try:
                webbrowser.open(f"http://127.0.0.1:{Config.PORT}")
            except Exception as e:
                print(f"[AutoBrowser] Notice: {e}")

        threading.Thread(target=auto_open_browser, daemon=True).start()

    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG, threaded=True)
