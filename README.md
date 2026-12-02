# VIGIL AI — Sleep AI & Real-Time Sleep Detection App

**VIGIL AI** (**VIGILAI**) is a cross-platform desktop **sleep detection app** built with Python, Flask, PyWebView, OpenCV, and Google MediaPipe Face Landmarker to monitor drowsiness and prolonged eye closure for Windows and macOS laptop users in real time.

## Download & Install (Windows & macOS Laptops)

- **Official Website:** https://vigilai-app.github.io/
- **[Download VIGILAI_Setup.exe (Windows 10/11 Setup Wizard Installer)](https://github.com/Jothis1234/VIGILAI/releases/download/v1.0.0/VIGILAI_Setup.exe)**
- **[Download VIGILAI_Mac.dmg (Apple MacBook / macOS Installer)](https://github.com/Jothis1234/VIGILAI/releases/download/v1.0.0/VIGILAI_Mac.dmg)** *(Open DMG, drag `VIGIL AI.app` to Applications; right-click → Open on first launch)*

> Note: Compiled installers (`~131 MB`) are hosted via **GitHub Releases** because they exceed GitHub's 100 MB Git object limit.

## Key Features

- **Cross-Platform Native Desktop Apps:** Microsoft-style Setup Wizard (`VIGILAI_Setup.exe`) for Windows and `.dmg` bundle (`VIGILAI_Mac.dmg`) for macOS laptops (Zero Chrome / Zero Terminal required).
- **Sleep AI 478-Landmark Tracking:** Uses Google MediaPipe Face Landmarker (`face_landmarker.task`) to compute Eye Aspect Ratio (EAR), Mouth Aspect Ratio (MAR), Head Pose (PnP pitch/roll), blink rate, and PERCLOS.
- **Schmitt Trigger Hysteresis & TV Immunity:** Dual EAR thresholds suppress blink/display flicker false alarms, while foreground operator locking ignores background faces (televisions or other screens).
- **Multi-Layer Acoustic & Visual Alarm (10s Rule):** Sustained eye closure exceeding 10 seconds triggers a compressed siren across PortAudio (`sounddevice`), Windows MCI/winsound, or macOS `afplay`, paired with an always-on-top alert dialog.
- **Dual Database & Analytics:** Supports MySQL (primary) with automatic SQLite fallback, live telemetry charts, session reports, and CSV export.

## Running from Source

```bash
pip install -r requirements.txt
pip install pywebview sounddevice
python desktop_app.py
```

## Building Installers

- **Windows:** `python build_desktop.py` then compile `installer.iss` with Inno Setup 6 (`installer_output/VIGILAI_Setup.exe`)
- **macOS:** `python build_macos.py` (`VIGILAI_Mac.dmg`, automated via `.github/workflows/build-macos.yml`)
