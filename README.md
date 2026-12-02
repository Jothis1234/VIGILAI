# VIGILAI — Sleep AI & Real-Time Sleep Detection App

**VIGILAI** (**Sleep AI** / **VIGIL//AI**) is a standalone Windows desktop **sleep detection app** built with Python, Flask, PyWebView, OpenCV, and Google MediaPipe Face Landmarker to monitor drowsiness and prolonged eye closure for computer workstation users in real time.

## Download & Install (Windows 10/11 64-bit)

- **Official Website:** https://jothis1234.github.io/VIGILAI/
- **[Download VIGILAI_Setup.exe (Windows Setup Wizard Installer)](https://github.com/Jothis1234/VIGILAI/releases/download/v1.0.0/VIGILAI_Setup.exe)** *(Recommended — Next/Browse/Shortcut/Finish wizard + Uninstaller)*
- **[Download SleepAI.exe (Portable Standalone EXE)](https://github.com/Jothis1234/VIGILAI/releases/download/v1.0.0/SleepAI.exe)**

> Note: Compiled Windows binaries (`~131 MB`) are hosted via **GitHub Releases** because they exceed GitHub's 100 MB Git object limit.

## Key Features

- **Native Windows Setup & Desktop Window:** Microsoft-style Windows Setup Wizard (`VIGILAI_Setup.exe`) and browser-free PyWebView desktop interface (Zero CMD / Zero Chrome).
- **Sleep AI 478-Landmark Tracking:** Uses Google MediaPipe Face Landmarker (`face_landmarker.task`) to compute Eye Aspect Ratio (EAR), Mouth Aspect Ratio (MAR), Head Pose (PnP pitch/roll), blink rate, and PERCLOS.
- **Schmitt Trigger Hysteresis & TV Immunity:** Dual EAR thresholds suppress blink/display flicker false alarms, while foreground operator locking ignores background faces (televisions or other screens).
- **Multi-Layer Acoustic & Visual Alarm (10s Rule):** Sustained eye closure exceeding 10 seconds triggers a high-penetration siren across PortAudio (`sounddevice`), Windows MCI, and `winsound`, paired with an always-on-top system alert popup.
- **Dual Database & Analytics:** Supports MySQL (primary) with automatic SQLite fallback, live telemetry charts, session reports, and CSV export.

## Running from Source

```bash
pip install -r requirements.txt
pip install pywebview sounddevice
python desktop_app.py
```

## Building Standalone EXE & Windows Installer

```bash
pip install pyinstaller
python build_desktop.py
# Then compile installer.iss with Inno Setup 6 to produce installer_output/VIGILAI_Setup.exe
```
