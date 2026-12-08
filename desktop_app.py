"""
VIGIL AI - Dedicated Desktop Application Launcher
Universal Windows 10/11 & macOS Desktop Wrapper.
Features:
- Safe writable log path fallback (works even in read-only Program Files)
- Instant dark loading screen while MediaPipe/OpenCV initializes
- PyWebView native window with automatic Microsoft Edge / Chrome App-Mode fallback
  so it opens reliably even on Windows PCs without WebView2 Runtime or .NET!
"""
import os
import sys
import time
import shutil
import socket
import threading
import traceback
import subprocess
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

for p in [str(BUNDLE_DIR), str(APP_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)


def _open_safe_log():
    candidates = [APP_DIR / "desktop_app.log"]
    if os.getenv("APPDATA"):
        candidates.append(Path(os.getenv("APPDATA")) / "VIGILAI" / "desktop_app.log")
    elif os.getenv("LOCALAPPDATA"):
        candidates.append(Path(os.getenv("LOCALAPPDATA")) / "VIGILAI" / "desktop_app.log")
    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fp = open(path, "a", encoding="utf-8", buffering=1)
            return fp, path
        except Exception:
            continue
    return None, None


_log_fp, LOG_FILE_PATH = _open_safe_log()
if _log_fp is not None:
    sys.stdout = _log_fp
    sys.stderr = _log_fp

print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] --- VIGIL AI Desktop Engine Booting ---")
print(f"APP_DIR: {APP_DIR}")
print(f"BUNDLE_DIR: {BUNDLE_DIR}")
print(f"IS_FROZEN: {IS_FROZEN}")
print(f"LOG_FILE_PATH: {LOG_FILE_PATH}")


def _show_fatal_error(msg):
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "VIGIL AI Error", 0x10)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display alert "VIGIL AI Error" message "{msg[:300]}" as critical'], check=False)
    except Exception:
        pass


# Single-Instance Guard
if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        MUTEX_NAME = "Global\\VIGILAI_SingleInstance_Mutex_2026"
        mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            print("[Launcher] Existing VIGIL AI instance detected. Focusing window.")
            hwnd = user32.FindWindowW(None, "VIGIL//AI — Sleep & Drowsiness Detection System")
            if not hwnd:
                WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                matches = []

                def _cb(h, lp):
                    if user32.IsWindowVisible(h):
                        ln = user32.GetWindowTextLengthW(h)
                        if ln > 0:
                            buf = ctypes.create_unicode_buffer(ln + 1)
                            user32.GetWindowTextW(h, buf, ln + 1)
                            if "VIGIL" in buf.value:
                                matches.append(h)
                    return True

                user32.EnumWindows(WNDENUMPROC(_cb), 0)
                if matches:
                    hwnd = matches[0]
            if hwnd:
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
            else:
                user32.MessageBoxW(0, "VIGIL AI is already starting or running in the background.", "VIGIL AI Notice", 0x40)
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

if sys.platform == "win32":
    os.environ.setdefault(
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
        "--disable-backgrounding-occluded-windows --disable-renderer-backgrounding --autoplay-policy=no-user-gesture-required"
    )


def _is_webview2_installed():
    """Checks Windows Registry for Edge WebView2 Runtime so we know if PyWebView EdgeChromium can run."""
    if sys.platform != "win32":
        return True
    try:
        import winreg
        guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        for hive, sub in [
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
        ]:
            try:
                with winreg.OpenKey(hive, sub) as k:
                    pv, _ = winreg.QueryValueEx(k, "pv")
                    if pv:
                        return True
            except FileNotFoundError:
                continue
    except Exception as e:
        print(f"[DesktopApp] WebView2 registry check warning: {e}")
    return False


def _find_edge_or_chrome():
    """Finds Microsoft Edge or Google Chrome executable for native --app fallback window."""
    if sys.platform == "win32":
        candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]
        for c in candidates:
            if c and os.path.exists(c):
                return c
        for name in ("msedge", "chrome"):
            found = shutil.which(name)
            if found:
                return found
    return None


def _launch_browser_app_fallback(url):
    """Launches Edge/Chrome in isolated frameless App Mode (--app=URL) so proc stays alive cleanly."""
    exe = _find_edge_or_chrome()
    if exe:
        import tempfile
        profile_dir = Path(tempfile.gettempdir()) / "vigilai_browser_app"
        profile_dir.mkdir(parents=True, exist_ok=True)
        print(f"[DesktopApp] Launching App-Mode Browser Window: {exe} --app={url}")
        try:
            t_start = time.time()
            proc = subprocess.Popen([
                exe,
                f"--app={url}",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--window-size=1320,850",
            ])
            proc.wait()
            if time.time() - t_start >= 3.0:
                return
        except Exception as e:
            print(f"[DesktopApp] App-mode browser launch warning: {e}")

    import webbrowser
    print(f"[DesktopApp] Opening default browser: {url}")
    webbrowser.open(url)
    while True:
        time.sleep(1)


def find_available_port(preferred_port=5000):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", preferred_port))
            return preferred_port
    except OSError:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


def wait_for_backend(port, timeout=45.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except (OSError, ConnectionRefusedError):
            time.sleep(0.2)
    return False


_repaint_lock = threading.Lock()
_is_nudging = False


def _nudge_webview_repaint(window):
    global _is_nudging
    if sys.platform != "win32" or _is_nudging:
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
                native.TopMost = True
                native.TopMost = False
                wv = getattr(native, "webview", None)
                if wv is not None:
                    wv.Visible = True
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
    threading.Timer(0.08, _nudge_webview_repaint, args=(window,)).start()


def restore_desktop_window(window):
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


LOADING_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
  body { margin:0; background:#0c0d11; color:#eceef4; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
         display:flex; flex-direction:column; align-items:center; justify-content:center; height:100vh; }
  .brand { font-size:2rem; font-weight:800; letter-spacing:0.06em; margin-bottom:14px; }
  .brand span { color:#f59e0b; }
  .sub { color:#9aa0b4; font-size:0.95rem; margin-bottom:22px; }
  .bar { width:220px; height:4px; background:#1c1f29; border-radius:4px; overflow:hidden; }
  .fill { width:45%; height:100%; background:#f59e0b; animation:slide 1.1s infinite ease-in-out; }
  @keyframes slide { 0%{transform:translateX(-100%)} 100%{transform:translateX(260%)} }
</style></head>
<body>
  <div class="brand">VIGIL<span>//AI</span></div>
  <div class="sub">Initializing AI Sleep &amp; Drowsiness Engine...</div>
  <div class="bar"><div class="fill"></div></div>
</body></html>"""


def main():
    try:
        port = find_available_port(5000)
        backend_state = {"ready": False, "error": None, "url": f"http://127.0.0.1:{port}/"}

        def _boot_backend():
            try:
                from config import Config
                Config.PORT = port
                from app import create_app
                from utils.setup_helper import is_setup_completed
                flask_app = create_app()
                backend_state["url"] = (
                    f"http://127.0.0.1:{port}/"
                    if is_setup_completed()
                    else f"http://127.0.0.1:{port}/setup"
                )
                import logging
                logging.getLogger("werkzeug").setLevel(logging.ERROR)
                print(f"[DesktopApp] Starting internal Flask engine on 127.0.0.1:{port}...")
                flask_app.run(host="127.0.0.1", port=port, debug=False, threaded=True, use_reloader=False)
            except Exception as exc:
                backend_state["error"] = f"{exc}\n\n{traceback.format_exc()}"
                print(f"[DesktopApp] Backend fatal error: {backend_state['error']}")

        threading.Thread(target=_boot_backend, daemon=True).start()

        # Check PyWebView availability safely (may fail on PCs without WebView2 or .NET)
        webview_mod = None
        can_use_webview = _is_webview2_installed()
        if can_use_webview:
            try:
                import webview as _wv
                webview_mod = _wv
            except Exception as wv_err:
                print(f"[DesktopApp] PyWebView import failed ({wv_err}). Will use Edge/Chrome App fallback.")
                can_use_webview = False
        else:
            print("[DesktopApp] Edge WebView2 Runtime not detected. Will use Edge/Chrome App fallback.")

        if can_use_webview and webview_mod is not None:
            from utils.setup_helper import browse_folder_dialog

            class DesktopApi:
                def __init__(self):
                    self._window = None

                def set_window(self, win):
                    self._window = win

                def browse_directory(self):
                    if self._window:
                        try:
                            res = self._window.create_file_dialog(webview_mod.FOLDER_DIALOG)
                            if res and len(res) > 0:
                                return res[0]
                        except Exception as e:
                            print(f"[DesktopApi] Window file dialog fallback: {e}")
                    return browse_folder_dialog()

            api = DesktopApi()
            window = webview_mod.create_window(
                title="VIGIL//AI — Sleep & Drowsiness Detection System",
                html=LOADING_HTML,
                width=1320,
                height=850,
                min_size=(960, 640),
                resizable=True,
                fullscreen=False,
                confirm_close=False,
                background_color="#0c0d11",
                js_api=api,
            )
            api.set_window(window)

            webview_ready = threading.Event()
            navigated_once = {"done": False}

            def _on_loaded():
                webview_ready.set()

            window.events.loaded += _on_loaded

            def _navigate_when_ready():
                if not wait_for_backend(port, timeout=45.0):
                    err = backend_state["error"] or f"Backend failed to respond on port {port} within 45s."
                    print(f"[DesktopApp] Timeout: {err}")
                    _show_fatal_error(f"Startup Error:\n\n{err}")
                    try:
                        window.destroy()
                    except Exception:
                        pass
                    return
                webview_ready.wait(timeout=15.0)
                if navigated_once["done"]:
                    return
                navigated_once["done"] = True
                try:
                    from utils.alerts import alert_manager
                    alert_manager.on_restore_window = lambda: restore_desktop_window(window)
                except Exception as e:
                    print(f"[DesktopApp] Alert hook warning: {e}")
                target = backend_state["url"]
                print(f"[DesktopApp] Backend online! Navigating to {target}")
                try:
                    window.load_url(target)
                except Exception as nav_err:
                    print(f"[DesktopApp] load_url warning: {nav_err}")

            window.events.restored += lambda: _schedule_repaint_nudge(window)
            threading.Thread(target=_navigate_when_ready, daemon=True).start()

            print("[DesktopApp] Starting PyWebView native GUI loop...")
            try:
                webview_mod.start(debug=False)
                print("[DesktopApp] Application window closed cleanly.")
                sys.exit(0)
            except Exception as gui_err:
                print(f"[DesktopApp] PyWebView GUI failure ({gui_err}). Activating browser fallback...")

        # Fallback path for Windows PCs without WebView2 / .NET
        if not wait_for_backend(port, timeout=45.0):
            err = backend_state["error"] or f"Backend failed to respond on port {port} within 45s."
            raise RuntimeError(err)
        _launch_browser_app_fallback(backend_state["url"])
        sys.exit(0)

    except Exception as e:
        err_msg = f"Application Launch Error:\n\n{e}\n\n{traceback.format_exc()}"
        print(err_msg)
        _show_fatal_error(err_msg)
        sys.exit(1)


if __name__ == "__main__":
    main()
