# VIGIL//AI — Sleep & Drowsiness Detection System

**VIGIL//AI** (`SleepAI.exe`) is a standalone native Windows desktop application built with Python, Flask, PyWebView, OpenCV, and Google MediaPipe Face Landmarker to monitor drowsiness and prolonged eye closure for computer workstation users in real time.

## Download Executable (Windows 10/11 64-bit)

Download the ready-to-run standalone executable (**no Python or browser installation required**) from the Releases section:

- **[Download SleepAI.exe (Latest Release)](https://github.com/Jothis1234/VIGILAI/releases/latest)**

> Note: `SleepAI.exe` (~130 MB) is distributed via **GitHub Releases** because it exceeds GitHub's 100 MB single-file Git object limit.

## Key Features

- **Native Desktop Window (Zero CMD / Zero Browser):** Powered by Flask + PyWebView (Edge WebView2) with a first-run setup wizard and optional desktop shortcut creation.
- **478-Landmark Real-Time AI Tracking:** Uses Google MediaPipe Face Landmarker (`face_landmarker.task`) to compute Eye Aspect Ratio (EAR), Mouth Aspect Ratio (MAR), Head Pose (PnP pitch/roll), blink rate, and PERCLOS.
- **Schmitt Trigger Hysteresis & Background Immunity:** Dual EAR thresholds suppress blink/display flicker false alarms, while multi-face foreground operator locking ignores background faces (such as televisions or secondary screens).
- **Multi-Layer Acoustic & Visual Alarm (10s Rule):** Sustained eye closure exceeding 10 seconds activates a compressed emergency siren across PortAudio (`sounddevice`), Windows MCI, and `winsound`, paired with an always-on-top system-modal alert popup.
- **Dual Database & Analytics:** Supports MySQL (primary) with automatic SQLite fallback, live telemetry charts, session reports, and CSV export.

## Running from Source

```bash
pip install -r requirements.txt
pip install pywebview sounddevice
python desktop_app.py
```

## Building the Executable

```bash
pip install pyinstaller
python build_desktop.py
```
