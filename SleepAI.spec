# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('C:/SleepAiexe/templates', 'templates'), ('C:/SleepAiexe/static', 'static'), ('C:/SleepAiexe/ai_engine/face_landmarker.task', 'ai_engine'), ('C:/SleepAiexe/database', 'database'), ('C:/SleepAiexe/app_icon.ico', '.')]
binaries = []
hiddenimports = ['webview', 'webview.platforms', 'webview.platforms.winforms', 'clr_loader', 'pythonnet', 'mediapipe', 'mediapipe.tasks', 'mediapipe.tasks.python', 'mediapipe.tasks.python.vision', 'cv2', 'numpy', 'pymysql', 'sqlite3', 'winsound', 'sounddevice', '_sounddevice_data', 'jinja2', 'werkzeug', 'routes', 'routes.main_routes', 'routes.monitoring_routes', 'routes.report_routes', 'utils', 'utils.setup_helper', 'utils.alerts', 'utils.database', 'ai_engine', 'ai_engine.face_detection', 'ai_engine.eye_detection', 'ai_engine.yawn_detection', 'ai_engine.head_pose', 'ai_engine.drowsiness_classifier', 'ai_engine.video_stream']
tmp_ret = collect_all('mediapipe')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('webview')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('sounddevice')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['C:/SleepAiexe/desktop_app.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SleepAI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/SleepAiexe/app_icon.ico'],
)
