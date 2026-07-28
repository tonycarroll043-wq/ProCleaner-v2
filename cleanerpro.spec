# PyInstaller spec for CleanerPro.
# Build with:  venv\Scripts\pyinstaller.exe cleanerpro.spec
#
# uac_admin=True embeds a manifest that makes Windows prompt for elevation
# when the built .exe is launched directly, so the runtime relaunch-as-admin
# path in main.py becomes a no-op fallback rather than the primary mechanism.

block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['win32timezone'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='CleanerPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    uac_admin=True,
    icon=None,
)
