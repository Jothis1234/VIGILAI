"""
VIGIL AI - Native Windows Desktop Application Builder
Packages desktop_app.py with PyInstaller in --onedir --noconsole mode,
bundling MSVC C++ runtime DLLs directly (no VC++ Redistributable required on target PCs)
and disabling UPX to prevent antivirus blocks and DLL load errors across Windows 10/11 PCs.
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def build():
    print("=" * 65)
    print(" BUILDING UNIVERSAL WINDOWS DESKTOP APPLICATION")
    print(" Target: C:\\VIGIL AI\\dist\\VIGILAI\\VIGILAI.exe (--onedir)")
    print("=" * 65)

    icon_path = BASE_DIR / "app_icon.ico"
    icon_arg = [f"--icon={icon_path}"] if icon_path.exists() else []

    data_args = [
        f"--add-data={BASE_DIR / 'templates'}{os.pathsep}templates",
        f"--add-data={BASE_DIR / 'static'}{os.pathsep}static",
        f"--add-data={BASE_DIR / 'ai_engine' / 'face_landmarker.task'}{os.pathsep}ai_engine",
        f"--add-data={BASE_DIR / 'database'}{os.pathsep}database",
        f"--add-data={icon_path}{os.pathsep}.",
    ]

    # Bundle MSVC 2015-2022 Runtime DLLs so target Windows 10/11 PCs never fail with missing DLLs
    vc_dlls = [
        "msvcp140.dll",
        "msvcp140_1.dll",
        "msvcp140_2.dll",
        "msvcp140_atomic_wait.dll",
        "msvcp140_codecvt_ids.dll",
        "concrt140.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "vcruntime140_threads.dll",
    ]
    binary_args = []
    for dll in vc_dlls:
        dll_path = Path(r"C:\Windows\System32") / dll
        if dll_path.exists():
            binary_args.append(f"--add-binary={dll_path}{os.pathsep}.")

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
        "--collect-all=sounddevice",
    ]

    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--noconsole",
        "--noupx",
        "--name=VIGILAI",
        *icon_arg,
        *data_args,
        *binary_args,
        *hidden_imports,
        str(BASE_DIR / "desktop_app.py"),
    ]

    print("[Build] Compiling universal Windows desktop bundle...")
    result = subprocess.run(cmd, cwd=str(BASE_DIR))
    if result.returncode == 0:
        dist_dir = BASE_DIR / "dist" / "VIGILAI"
        exe_file = dist_dir / "VIGILAI.exe"
        if exe_file.exists():
            print("\n" + "=" * 65)
            print(" UNIVERSAL WINDOWS BUILD SUCCESSFUL!")
            print(f" Bundle Dir: {dist_dir}")
            print(f" Entry EXE:  {exe_file}")
            print("=" * 65)
    else:
        print(f"\n[Build Error] PyInstaller exited with code {result.returncode}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    build()
