"""
SleepAI - Native Windows Desktop Application Builder
Packages desktop_app.py with PyInstaller in --noconsole (windowed) mode
so it runs directly as a native Windows desktop application with its own window,
without opening any black CMD console window or external Google Chrome browser.
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def build():
    print("=" * 65)
    print(" BUILDING NATIVE WINDOWS DESKTOP APPLICATION")
    print(" Target: C:\\SleepAiexe\\SleepAI.exe (Windowed / No CMD / No Chrome)")
    print("=" * 65)

    icon_path = BASE_DIR / "app_icon.ico"
    icon_arg = [f"--icon={icon_path}"] if icon_path.exists() else []

    # Bundle all application assets
    data_args = [
        f"--add-data={BASE_DIR / 'templates'}{os.pathsep}templates",
        f"--add-data={BASE_DIR / 'static'}{os.pathsep}static",
        f"--add-data={BASE_DIR / 'ai_engine' / 'face_landmarker.task'}{os.pathsep}ai_engine",
        f"--add-data={BASE_DIR / 'database'}{os.pathsep}database",
        f"--add-data={icon_path}{os.pathsep}."
    ]

    hidden_imports = [
        "--hidden-import=webview",
        "--hidden-import=webview.platforms",
        "--hidden-import=webview.platforms.winforms",
        "--hidden-import=clr_loader",
        "--hidden-import=pythonnet",
        "--hidden-import=mediapipe",
        "--hidden-import=mediapipe.tasks",
        "--hidden-import=mediapipe.tasks.python",
        "--hidden-import=mediapipe.tasks.python.vision",
        "--hidden-import=cv2",
        "--hidden-import=numpy",
        "--hidden-import=pymysql",
        "--hidden-import=sqlite3",
        "--hidden-import=winsound",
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
        "--collect-all=sounddevice"
    ]

    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",      # <--- Native Windowed Desktop App (NO CMD terminal window!)
        "--noconsole",     # <--- Ensure no console appears
        "--name=SleepAI",
        *icon_arg,
        *data_args,
        *hidden_imports,
        str(BASE_DIR / "desktop_app.py")
    ]

    print("[Build] Compiling native desktop executable...")
    print(" ".join(cmd))
    print()

    result = subprocess.run(cmd, cwd=str(BASE_DIR))
    if result.returncode == 0:
        dist_exe = BASE_DIR / "dist" / "SleepAI.exe"
        target_exe = BASE_DIR / "SleepAI.exe"

        if dist_exe.exists():
            shutil.copy2(dist_exe, target_exe)
            size_mb = target_exe.stat().st_size / (1024 * 1024)
            print("\n" + "=" * 65)
            print(" DESKTOP APPLICATION BUILD SUCCESSFUL!")
            print(f" Executable: {target_exe}")
            print(f" Size: {size_mb:.1f} MB")
            print(" Window Mode: Native Desktop App (Zero CMD, Zero Chrome)")
            print("=" * 65)
    else:
        print(f"\n[Build Error] PyInstaller exited with code {result.returncode}")

if __name__ == "__main__":
    build()
