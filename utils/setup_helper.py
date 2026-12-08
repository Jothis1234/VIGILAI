"""
SleepAI - First-Run Setup & Windows Desktop Shortcut Helper
Manages destination folder configuration, desktop shortcut creation,
and first-run wizard state persistence.
"""
import os
import sys
import json
import tempfile
import subprocess
from pathlib import Path
from config import Config

def get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent

def get_config_path():
    """Returns persistent setup config path across Windows and macOS."""
    if sys.platform == "darwin":
        config_dir = Path.home() / "Library" / "Application Support" / "VIGILAI"
    elif os.getenv("APPDATA"):
        config_dir = Path(os.getenv("APPDATA")) / "VIGILAI"
    else:
        config_dir = get_app_dir() / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "setup_config.json"

def is_setup_completed():
    """Checks if first-time setup wizard has already been completed."""
    # Check %APPDATA% config
    cfg_file = get_config_path()
    if cfg_file.exists():
        try:
            with open(cfg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data.get("setup_completed"):
                    return True
        except Exception:
            pass

    # Also check local app directory
    local_cfg = get_app_dir() / "setup_config.json"
    if local_cfg.exists():
        try:
            with open(local_cfg, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data.get("setup_completed"):
                    return True
        except Exception:
            pass

    return False

def get_saved_storage_path():
    """Returns the user-chosen storage path, or writable platform default."""
    if sys.platform != "win32":
        default_dir = str(Path.home() / "VIGILAI_Data")
    else:
        local_app = os.getenv("LOCALAPPDATA") or str(Path.home() / "Documents")
        default_dir = str(Path(local_app) / "VIGILAI" / "Data")
    cfg_file = get_config_path()
    if cfg_file.exists():
        try:
            with open(cfg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("storage_path", default_dir)
        except Exception:
            pass
    return default_dir

def create_desktop_shortcut(target_exe=None, icon_path=None):
    """
    Creates a native Desktop Shortcut (.lnk on Windows, alias/symlink on macOS).
    """
    if sys.platform != "win32":
        return True
    try:
        app_dir = get_app_dir()
        if not target_exe:
            if getattr(sys, "frozen", False):
                target_exe = sys.executable
            else:
                target_exe = str(app_dir / "VIGILAI.exe")

        if not icon_path:
            icon_candidate = app_dir / "app_icon.ico"
            if icon_candidate.exists():
                icon_path = str(icon_candidate)
            else:
                icon_path = str(target_exe)

        desktop = Path(os.environ.get("USERPROFILE", "C:\\Users\\Default")) / "Desktop"
        shortcut_file = desktop / "VIGIL AI.lnk"
        working_dir = str(Path(target_exe).parent)

        vbs_code = f'''Set oWS = WScript.CreateObject("WScript.Shell")
sLinkFile = "{str(shortcut_file)}"
Set oLink = oWS.CreateShortcut(sLinkFile)
oLink.TargetPath = "{str(target_exe)}"
oLink.WorkingDirectory = "{working_dir}"
oLink.IconLocation = "{str(icon_path)}, 0"
oLink.Description = "VIGIL//AI - AI Sleep and Drowsiness Detection System"
oLink.Save
'''
        temp_vbs = Path(tempfile.gettempdir()) / "create_sleepai_sc.vbs"
        temp_vbs.write_text(vbs_code, encoding="utf-8")
        subprocess.run(["cscript", "//nologo", str(temp_vbs)], check=True, capture_output=True)
        if temp_vbs.exists():
            temp_vbs.unlink()

        return shortcut_file.exists()
    except Exception as e:
        print(f"[SetupHelper] Failed to create shortcut: {e}")
        return False

def browse_folder_dialog(title="Select VIGIL AI Application Storage Directory"):
    """Opens a native Folder Dialog across Windows and macOS."""
    try:
        if sys.platform == "darwin":
            res = subprocess.run(
                ["osascript", "-e", f'POSIX path of (choose folder with prompt "{title}")'],
                capture_output=True,
                text=True,
            )
            chosen = res.stdout.strip()
            if chosen and os.path.exists(chosen):
                return chosen
            return ""
        ps_cmd = f'''Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.FolderBrowserDialog; $f.Description = "{title}"; $f.ShowNewFolderButton = $true; if ($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {{ Write-Output $f.SelectedPath }}'''
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
        chosen = res.stdout.strip()
        if chosen and os.path.exists(chosen):
            return chosen
    except Exception as e:
        print(f"[SetupHelper] Browse folder error: {e}")
    return ""

def complete_setup(storage_path, create_shortcut=True):
    """
    Applies initial configuration:
    1. Creates target storage directory.
    2. Creates Desktop shortcut if requested.
    3. Persists setup_config.json.
    """
    # 1. Create storage folder
    storage_dir = Path(storage_path)
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / "database").mkdir(parents=True, exist_ok=True)
    (storage_dir / "sessions").mkdir(parents=True, exist_ok=True)

    # 2. Create shortcut
    shortcut_created = False
    if create_shortcut:
        shortcut_created = create_desktop_shortcut()

    # 3. Save config
    config_data = {
        "setup_completed": True,
        "storage_path": str(storage_dir),
        "desktop_shortcut_created": shortcut_created,
        "first_run_time": str(Path().stat().st_ctime if Path().exists() else "")
    }

    # Write to %APPDATA%
    cfg_file = get_config_path()
    with open(cfg_file, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=4)

    # Also write to app dir
    try:
        local_cfg = get_app_dir() / "setup_config.json"
        with open(local_cfg, "w", encoding="utf-8") as f:
            json.dump(config_data, f, indent=4)
    except Exception:
        pass

    return config_data
