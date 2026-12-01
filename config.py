"""
SleepAI - Application Configuration
Centralized configuration settings for the AI-Based Sleep and Drowsiness Detection System.
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Base Directory Resolution (Supports both PyInstaller executable and source script)
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(sys._MEIPASS)
    APP_DIR = Path(sys.executable).resolve().parent
    IS_FROZEN = True
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APP_DIR = BUNDLE_DIR
    IS_FROZEN = False

BASE_DIR = BUNDLE_DIR

# Load environment variables if .env exists
env_path = APP_DIR / ".env"
if env_path.exists():
    load_dotenv(env_path)
elif (BUNDLE_DIR / ".env").exists():
    load_dotenv(BUNDLE_DIR / ".env")

class Config:
    BASE_DIR = BASE_DIR
    APP_DIR = APP_DIR
    IS_FROZEN = IS_FROZEN

    # Folders for Flask template & static resolution
    TEMPLATE_FOLDER = str(BUNDLE_DIR / "templates")
    STATIC_FOLDER = str(BUNDLE_DIR / "static")

    # Flask Settings
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "sleepai-production-key-2026-bca")
    DEBUG = False if IS_FROZEN else (os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1", "yes"))
    PORT = int(os.getenv("PORT", 5000))

    # MySQL Database Settings (XAMPP default)
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "sleep_detector")

    # Local SQLite Fallback Path (persisted in app directory next to exe)
    SQLITE_PATH = APP_DIR / "database" / "sleep_detector.sqlite"

    # Camera Settings
    CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", 0))
    FRAME_WIDTH = 640
    FRAME_HEIGHT = 480
    FPS = 30

    # AI Detection Thresholds
    # Eye Aspect Ratio (EAR) - slightly tolerant of natural eye closure & dim lighting
    EAR_THRESHOLD = float(os.getenv("EAR_THRESHOLD", 0.24))
    # Eye closure duration (in seconds) required before triggering the sleep alarm
    EYE_CLOSURE_ALARM_SECONDS = float(os.getenv("EYE_CLOSURE_ALARM_SECONDS", 10.0))
    # Consecutive closed frames before triggering prolonged closure warning (~10 seconds at 25-30 FPS)
    CONSECUTIVE_FRAMES_CLOSED = int(os.getenv("CONSECUTIVE_FRAMES_CLOSED", 250))
    # Frames indicating a single normal blink (typically 2-6 frames)
    BLINK_MIN_FRAMES = 2
    BLINK_MAX_FRAMES = 8

    # Mouth Aspect Ratio (MAR) for Yawning Detection
    MAR_YAWN_THRESHOLD = float(os.getenv("MAR_YAWN_THRESHOLD", 0.60))
    # Consecutive frames mouth is wide open to classify as a yawn (not talking/smiling)
    YAWN_CONSECUTIVE_FRAMES = int(os.getenv("YAWN_CONSECUTIVE_FRAMES", 15))

    # Head Pose Pitch (Droop/Nodding off) threshold in degrees
    # Negative pitch typically indicates head tilting downwards
    HEAD_PITCH_DROOP_THRESHOLD = float(os.getenv("HEAD_PITCH_DROOP_THRESHOLD", -18.0))
    # Severe side head tilt (Roll) in degrees
    HEAD_ROLL_TILT_THRESHOLD = float(os.getenv("HEAD_ROLL_TILT_THRESHOLD", 25.0))

    # Drowsiness Classification Score Weights
    # 0 - 35%: Awake / Alert
    # 36 - 69%: Warning
    # 70 - 100%: Severe Drowsiness
    WEIGHT_EAR_CLOSURE = 0.45
    WEIGHT_YAWN = 0.25
    WEIGHT_HEAD_DROOP = 0.20
    WEIGHT_BLINK_ANOMALY = 0.10

    # Audio Alert Settings
    ALERT_SOUND_ENABLED = os.getenv("ALERT_SOUND_ENABLED", "True").lower() in ("true", "1", "yes")
    ALERT_SOUND_PATH = BASE_DIR / "static" / "sounds" / "alert.wav"
    ALERT_COOLDOWN_SECONDS = 1.8  # seconds between alarm beeps
    SLEEP_ALARM_DURATION = float(os.getenv("SLEEP_ALARM_DURATION", 10.0))  # 10s alarm when sleep is detected
    EYES_NOT_DETECTED_TIMEOUT = float(os.getenv("EYES_NOT_DETECTED_TIMEOUT", 25.0))  # 25s warning when eyes not detected
