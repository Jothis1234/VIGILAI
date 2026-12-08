"""
VIGIL AI - Native Windows Desktop Application Builder
Packages desktop_app.py with PyInstaller in --onedir --noconsole mode,
excludes heavy unused modules (matplotlib, PIL, tkinter, scipy, pandas),
prunes unused cross-arch/FFmpeg binaries, and bundles MSVC C++ runtime DLLs directly.
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _prune_unused_bundle_files(dist_dir: Path):
    """Removes unused FFmpeg, non-x64, Android, and license bloat from _internal."""
    internal = dist_dir / "_internal"
    if not internal.exists():
        return

    removed_bytes = 0

    def _rm(path: Path):
        nonlocal removed_bytes
        if not path.exists():
            return
        try:
            if path.is_dir():
                sz = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
                shutil.rmtree(path, ignore_errors=True)
                removed_bytes += sz
            else:
                sz = path.stat().st_size
                path.unlink()
                removed_bytes += sz
            print(f"[Prune] Removed {path.relative_to(dist_dir)} ({sz / (1024*1024):.2f} MB)")
        except Exception as e:
            print(f"[Prune] Warning removing {path}: {e}")

    # 1. Remove 39MB FFmpeg DLL (live camera uses DirectShow/MSMF, not video file transcoding)
    for ff in (internal / "cv2").glob("opencv_videoio_ffmpeg*.dll"):
        _rm(ff)

    # 2. Remove unused MediaPipe license notice dump (~2.4 MB)
    for mp_info in internal.glob("mediapipe-*.dist-info"):
        _rm(mp_info / "licenses")

    # 3. Remove unused non-Windows-x64 PyWebView & PortAudio binaries
    for rel in [
        "webview/lib/pywebview-android.jar",
        "webview/lib/WebBrowserInterop.x86.dll",
        "webview/lib/runtimes/win-x86",
        "webview/lib/runtimes/win-arm64",
        "webview/platforms/android",
        "webview/platforms/cocoa.py",
        "webview/platforms/gtk.py",
        "webview/platforms/qt.py",
        "_sounddevice_data/portaudio-binaries/libportaudio.dylib",
        "_sounddevice_data/portaudio-binaries/libportaudio32bit.dll",
        "_sounddevice_data/portaudio-binaries/libportaudio32bit-asio.dll",
        "_sounddevice_data/portaudio-binaries/libportaudioarm64.dll",
        "_sounddevice_data/portaudio-binaries/libportaudioarm64-asio.dll",
    ]:
        _rm(internal / rel)

    print(f"[Prune] Total trimmed from bundle: {removed_bytes / (1024*1024):.2f} MB")


def build():
    print("=" * 65)
    print(" BUILDING COMPACT UNIVERSAL WINDOWS DESKTOP APPLICATION")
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

    excludes = [
        "--exclude-module=matplotlib",
        "--exclude-module=mpl_toolkits",
        "--exclude-module=PIL",
        "--exclude-module=Pillow",
        "--exclude-module=tkinter",
        "--exclude-module=_tkinter",
        "--exclude-module=tcl",
        "--exclude-module=tk",
        "--exclude-module=contourpy",
        "--exclude-module=kiwisolver",
        "--exclude-module=scipy",
        "--exclude-module=pandas",
        "--exclude-module=IPython",
        "--exclude-module=unittest",
        "--exclude-module=pydoc",
        "--exclude-module=doctest",
        "--exclude-module=test",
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
        *excludes,
        *hidden_imports,
        str(BASE_DIR / "desktop_app.py"),
    ]

    print("[Build] Compiling compact universal Windows desktop bundle...")
    result = subprocess.run(cmd, cwd=str(BASE_DIR))
    if result.returncode == 0:
        dist_dir = BASE_DIR / "dist" / "VIGILAI"
        _prune_unused_bundle_files(dist_dir)
        exe_file = dist_dir / "VIGILAI.exe"
        total_mb = sum(f.stat().st_size for f in dist_dir.rglob("*") if f.is_file()) / (1024 * 1024)
        if exe_file.exists():
            print("\n" + "=" * 65)
            print(" COMPACT WINDOWS BUILD SUCCESSFUL!")
            print(f" Bundle Dir: {dist_dir}")
            print(f" Total Size: {total_mb:.2f} MB")
            print("=" * 65)
    else:
        print(f"\n[Build Error] PyInstaller exited with code {result.returncode}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    build()
