"""
VIGIL//AI - Dedicated Desktop Application Launcher
Runs the AI Sleep & Drowsiness Detection System in a native standalone Windows desktop window.
No CMD window, No Chrome browser required.
Includes first-time setup wizard, single-instance protection, and self-healing resilience.
"""
import os
import sys
import time
import socket
import threading
import traceback
from pathlib import Path

# Resolve base directories for both source execution and PyInstaller bundled executable
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(sys._MEIPASS)
    APP_DIR = Path(sys.executable).resolve().parent
    IS_FROZEN = True
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APP_DIR = BUNDLE_DIR
    IS_FROZEN = False

# Ensure bundle and app directories are at the front of sys.path
for p in [str(BUNDLE_DIR), str(APP_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Redirect stdout / stderr to persistent log file so errors are never lost in windowed mode
LOG_FILE_PATH = APP_DIR / "desktop_app.log"
try:
    log_fp = open(LOG_FILE_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = log_fp
    sys.stderr = log_fp
except Exception:
    pass

print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] --- SleepAI Desktop Engine Booting ---")
print(f"APP_DIR: {APP_DIR}")
print(f"BUNDLE_DIR: {BUNDLE_DIR}")
print(f"IS_FROZEN: {IS_FROZEN}")

# Single-Instance Guard (Win32 Named Mutex on Windows, flock on macOS/Linux)
if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        MUTEX_NAME = "Global\\SleepAI_SingleInstance_Mutex_2026"
        mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            print("[Launcher] Existing VIGIL AI instance detected. Focusing window.")
            hwnd = user32.FindWindowW(None, "VIGIL//AI — Sleep & Drowsiness Detection System")
            if hwnd:
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
            else:
                user32.MessageBoxW(0, "VIGIL AI is already running.", "VIGIL AI Notice", 0x40)
            sys.exit(0)
    except Exception as e:
        print(f"[Launcher] Mutex warning: {e}")
else:
    try:
        import fcntl
        _lock_fp = open(os.path.join(os.path.expanduser("~"), ".vigilai.lock"), "w")
        fcntl.flock(_lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[Launcher] Existing VIGIL AI instance detected.")
        sys.exit(0)
    except Exception as e:
        print(f"[Launcher] Lockfile warning: {e}")

# Ensure Chromium/Edge WebView2 never suspends or blanks white when minimized or behind other apps
if sys.platform == "win32":
    os.environ.setdefault(
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
        "--disable-backgrounding-occluded-windows --disable-renderer-backgrounding --autoplay-policy=no-user-gesture-required"
    )

# Import core dependencies
import webview
from app import create_app
from config import Config
from utils.alerts import alert_manager
from utils.setup_helper import is_setup_completed, browse_folder_dialog

class DesktopApi:
    """JavaScript bridge exposed to frontend in PyWebView."""
    def __init__(self):
        self._window = None

    def set_window(self, window):
        self._window = window

    def browse_directory(self):
        """Opens native folder dialog."""
        if self._window:
            try:
                res = self._window.create_file_dialog(webview.FOLDER_DIALOG)
                if res and len(res) > 0:
                    return res[0]
            except Exception as e:
                print(f"[DesktopApi] Window file dialog fallback: {e}")
        return browse_folder_dialog()

def find_available_port(preferred_port=5000):
    """Finds an available local port for the internal Flask backend."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", preferred_port))
            return preferred_port
    except OSError:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

def wait_for_backend(port, timeout=25.0):
    """Actively polls the local port until Flask backend is ready to accept HTTP traffic."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except (OSError, ConnectionRefusedError):
            time.sleep(0.2)
    return False

def run_backend(app, port):
    """Runs the Flask server silently in a background daemon thread."""
    try:
        import logging
        log = logging.getLogger("werkzeug")
        log.setLevel(logging.ERROR)
        app.run(host="127.0.0.1", port=port, debug=False, threaded=True, use_reloader=False)
    except Exception as e:
        print(f"[DesktopApp] Server exception: {e}")

_repaint_lock = threading.Lock()
_is_nudging = False


def _nudge_webview_repaint(window):
    """Forces WinForms and Edge WebView2 Chromium surface to repaint cleanly after restore."""
    global _is_nudging
    if sys.platform != "win32":
        return
    if _is_nudging:
        return
    with _repaint_lock:
        if _is_nudging:
            return
        _is_nudging = True
        try:
            native = getattr(window, "native", None)
            if native is None:
                return
            import System.Windows.Forms as WinForms
            from System import Func, Type

            def _on_ui_thread():
                if native.WindowState == WinForms.FormWindowState.Minimized:
                    native.WindowState = WinForms.FormWindowState.Normal
                native.Visible = True
                native.Activate()
                native.BringToFront()
                # Brief TopMost toggle bypasses Windows foreground lock reliably
                native.TopMost = True
                native.TopMost = False
                wv = getattr(native, "webview", None)
                if wv is not None:
                    wv.Visible = True
                    # 1px size nudge guarantees CoreWebView2Controller bounds & GPU swapchain redraw
                    w = native.Width
                    native.Width = w + 1
                    native.Width = w
                    wv.Invalidate(True)
                    wv.Update()
                native.PerformLayout()
                native.Invalidate(True)
                native.Update()

            if native.InvokeRequired:
                native.Invoke(Func[Type](_on_ui_thread))
            else:
                _on_ui_thread()
        except Exception as e:
            print(f"[DesktopApp] Repaint nudge notice: {e}")
        finally:
            _is_nudging = False


def _schedule_repaint_nudge(window):
    """Schedules repaint asynchronously so WinForms on_resize finishes updating old_state first."""
    threading.Timer(0.08, _nudge_webview_repaint, args=(window,)).start()


def restore_desktop_window(window):
    """Thread-safe restore from minimized/background state without white blanking."""
    try:
        if sys.platform == "win32":
            native = getattr(window, "native", None)
            if native is not None:
                import System.Windows.Forms as WinForms
                if native.WindowState == WinForms.FormWindowState.Minimized:
                    window.restore()
        else:
            window.restore()
        window.show()
    except Exception:
        try:
            window.restore()
            window.show()
        except Exception:
            pass
    _nudge_webview_repaint(window)

    def _delayed_dom_sync():
        for delay_s in (0.12, 0.35):
            time.sleep(delay_s)
            try:
                _nudge_webview_repaint(window)
                window.evaluate_js("""
                    (function() {
                        try {
                            window.dispatchEvent(new Event('resize'));
                            if (typeof hideSirenModal === 'function') hideSirenModal();
                            if (typeof hideAlertBanner === 'function') hideAlertBanner();
                            const img = document.getElementById('directVideoFeed');
                            if (img && (!img.complete || img.naturalWidth === 0)) {
                                img.src = '/video_feed?t=' + Date.now();
                            }
                            if (window.location.pathname !== '/monitoring' && typeof isMonitoringActive !== 'undefined' && isMonitoringActive) {
                                window.location.href = '/monitoring';
                            }
                        } catch (e) {}
                    })();
                """)
            except Exception:
                pass

    threading.Thread(target=_delayed_dom_sync, daemon=True).start()


def main():
    try:
        port = find_available_port(5000)
        Config.PORT = port
        flask_app = create_app()

        # 1. Start Flask in background daemon thread
        print(f"[DesktopApp] Starting internal Flask engine on 127.0.0.1:{port}...")
        server_thread = threading.Thread(target=run_backend, args=(flask_app, port), daemon=True)
        server_thread.start()

        # 2. Actively poll until the server is alive and accepting connections
        print("[DesktopApp] Waiting for backend socket readiness...")
        is_ready = wait_for_backend(port, timeout=25.0)
        if not is_ready:
            raise RuntimeError(f"Internal Flask backend failed to bind to 127.0.0.1:{port} within 25 seconds.")
        print(f"[DesktopApp] Backend online and responding on port {port}.")

        # 3. Determine initial URL: first-run setup wizard or main dashboard
        if not is_setup_completed():
            initial_url = f"http://127.0.0.1:{port}/setup"
            print(f"[DesktopApp] First-run detected. Routing to setup wizard: {initial_url}")
        else:
            initial_url = f"http://127.0.0.1:{port}/"
            print(f"[DesktopApp] Routing to main interface: {initial_url}")

        # 4. Locate icon file
        icon_candidate = BUNDLE_DIR / "app_icon.ico"
        if not icon_candidate.exists():
            icon_candidate = APP_DIR / "app_icon.ico"

        # 5. Create native Windows desktop window (Zero CMD, Zero Chrome)
        # Use matching dark obsidian background_color so WebView2 never flashes white
        api = DesktopApi()
        window = webview.create_window(
            title="VIGIL//AI — Sleep & Drowsiness Detection System",
            url=initial_url,
            width=1320,
            height=850,
            min_size=(960, 640),
            resizable=True,
            fullscreen=False,
            confirm_close=False,
            background_color="#0c0d11",
            js_api=api
        )
        api.set_window(window)

        # Register thread-safe window restore hook for AlertManager & taskbar restores
        alert_manager.on_restore_window = lambda: restore_desktop_window(window)
        window.events.restored += lambda: _schedule_repaint_nudge(window)

        print("[DesktopApp] Starting PyWebView native GUI loop...")
        try:
            webview.start(debug=False)
        except Exception as gui_err:
            print(f"[DesktopApp] PyWebView GUI failure ({gui_err}). Activating browser fallback...")
            import webbrowser
            webbrowser.open(initial_url)
            # Keep server running if browser fallback is active
            while True:
                time.sleep(1)

        print("[DesktopApp] Application window closed cleanly.")
        sys.exit(0)

    except Exception as e:
        err_msg = f"Application Launch Error:\n\n{e}\n\n{traceback.format_exc()}"
        print(err_msg)
        try:
            if sys.platform == "win32":
                ctypes.windll.user32.MessageBoxW(0, err_msg, "VIGIL AI Fatal Error", 0x10)
            elif sys.platform == "darwin":
                import subprocess
                subprocess.run(["osascript", "-e", f'display alert "VIGIL AI Fatal Error" message "{str(e)}" as critical'], check=False)
        except Exception:
            pass
        sys.exit(1)

if __name__ == "__main__":
    main()
