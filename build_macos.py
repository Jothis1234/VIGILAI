"""
VIGIL AI - macOS Application & DMG Builder
Packages desktop_app.py into a native macOS .app bundle with Camera Privacy metadata
and creates a drag-to-Applications DMG installer (VIGILAI_Mac.dmg).
Run on macOS (e.g. Apple Silicon MacBook or GitHub Actions macos-latest).
"""
import os
import sys
import shutil
import plistlib
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def build_macos():
    if sys.platform != "darwin":
        raise RuntimeError("build_macos.py must be executed on macOS (darwin).")

    icon_path = BASE_DIR / "app_icon.ico"
    icon_arg = [f"--icon={icon_path}"] if icon_path.exists() else []

    data_args = [
        f"--add-data={BASE_DIR / 'templates'}{os.pathsep}templates",
        f"--add-data={BASE_DIR / 'static'}{os.pathsep}static",
        f"--add-data={BASE_DIR / 'ai_engine' / 'face_landmarker.task'}{os.pathsep}ai_engine",
        f"--add-data={BASE_DIR / 'database'}{os.pathsep}database",
    ]
    if icon_path.exists():
        data_args.append(f"--add-data={icon_path}{os.pathsep}.")

    hidden_imports = [
        "--hidden-import=webview",
        "--hidden-import=webview.platforms.cocoa",
        "--hidden-import=mediapipe",
        "--hidden-import=mediapipe.tasks",
        "--hidden-import=mediapipe.tasks.python",
        "--hidden-import=mediapipe.tasks.python.vision",
        "--hidden-import=cv2",
        "--hidden-import=numpy",
        "--hidden-import=pymysql",
        "--hidden-import=sqlite3",
        "--hidden-import=sounddevice",
        "--hidden-import=_sounddevice_data",
        "--hidden-import=jinja2",
        "--hidden-import=werkzeug",
        "--hidden-import=routes",
        "--hidden-import=routes.main_routes",
        "--hidden-import=routes.monitoring_routes",
        "--hidden-import=routes.report_routes",
        "--hidden-import=utils",
        "--hidden-import=utils.setup_helper",
        "--hidden-import=utils.alerts",
        "--hidden-import=utils.database",
        "--hidden-import=ai_engine",
        "--hidden-import=ai_engine.face_detection",
        "--hidden-import=ai_engine.eye_detection",
        "--hidden-import=ai_engine.yawn_detection",
        "--hidden-import=ai_engine.head_pose",
        "--hidden-import=ai_engine.drowsiness_classifier",
        "--hidden-import=ai_engine.video_stream",
        "--collect-all=mediapipe",
        "--collect-all=webview",
        "--collect-all=sounddevice",
    ]

    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name=VIGILAI",
        "--osx-bundle-identifier=io.github.vigilaiapp.vigilai",
        *icon_arg,
        *data_args,
        *hidden_imports,
        str(BASE_DIR / "desktop_app.py"),
    ]

    print("[macOS Build] Running PyInstaller...")
    subprocess.run(cmd, cwd=str(BASE_DIR), check=True)

    app_bundle = BASE_DIR / "dist" / "VIGILAI.app"
    plist_path = app_bundle / "Contents" / "Info.plist"
    if not plist_path.exists():
        raise FileNotFoundError(f"Expected Info.plist not found at {plist_path}")

    with open(plist_path, "rb") as f:
        plist = plistlib.load(f)

    plist["CFBundleDisplayName"] = "VIGIL AI"
    plist["CFBundleName"] = "VIGIL AI"
    plist["CFBundleShortVersionString"] = "1.0.0"
    plist["NSHighResolutionCapable"] = True
    plist["NSCameraUsageDescription"] = (
        "VIGIL AI needs camera access to monitor eye closure and drowsiness in real time."
    )
    plist["NSAudioCaptureUsageDescription"] = (
        "VIGIL AI uses audio output to play drowsiness warning sirens."
    )

    with open(plist_path, "wb") as f:
        plistlib.dump(plist, f)

    dmg_stage = BASE_DIR / "dmg_stage"
    if dmg_stage.exists():
        shutil.rmtree(dmg_stage)
    dmg_stage.mkdir(parents=True, exist_ok=True)

    shutil.copytree(app_bundle, dmg_stage / "VIGIL AI.app", symlinks=True)
    os.symlink("/Applications", dmg_stage / "Applications")

    dmg_out = BASE_DIR / "VIGILAI_Mac.dmg"
    if dmg_out.exists():
        dmg_out.unlink()

    subprocess.run(
        [
            "hdiutil",
            "create",
            "-volname", "VIGIL AI",
            "-srcfolder", str(dmg_stage),
            "-ov",
            "-format", "UDZO",
            str(dmg_out),
        ],
        check=True,
    )
    print(f"[macOS Build] Created {dmg_out} ({dmg_out.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    build_macos()
