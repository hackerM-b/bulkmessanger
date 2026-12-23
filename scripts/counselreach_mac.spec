# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller macOS specification for Apaka Legal Bulk Messenger (.app bundle)."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "alembic"), "alembic"),
    (str(ROOT / "alembic.ini"), "."),
]
datas += collect_data_files("certifi")
datas += collect_data_files("phonenumbers")
datas += collect_data_files("docx")

hiddenimports = [
    "sqlalchemy.dialects.sqlite",
    "alembic",
    "alembic.runtime.migration",
    "alembic.script",
    "alembic.config",
    "keyring.backends.macOS",
    "openpyxl",
    "xlrd",
    "pypdf",
    "docx",
    "phonenumbers",
    "email_validator",
    "googleapiclient.discovery",
    "google_auth_oauthlib.flow",
    "google.auth.transport.requests",
    "google.oauth2.credentials",
    "msal",
    "PySide6.QtSvg",
    "PySide6.QtWidgets",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
]
hiddenimports += collect_submodules("keyring.backends")

excludes = [
    "tkinter",
    "matplotlib",
    "numpy",
    "pandas",
    "scipy",
    "pytest",
    "IPython",
    "PyQt5",
    "PyQt6",
]

icns_path = ROOT / "assets" / "apaka_legal.icns"

a = Analysis(
    [str(ROOT / "counselreach" / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ApakaLegalBulkMessenger",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ApakaLegalBulkMessenger",
)

app = BUNDLE(
    coll,
    name="ApakaLegalBulkMessenger.app",
    icon=str(icns_path) if icns_path.exists() else None,
    bundle_identifier="com.apakalegal.bulkmessenger",
    info_plist={
        "CFBundleName": "Apaka Legal Bulk Messenger",
        "CFBundleDisplayName": "Apaka Legal Bulk Messenger",
        "CFBundleShortVersionString": "1.1.0",
        "CFBundleVersion": "1.1.0",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",
        "NSRequiresAquaSystemAppearance": False,
    },
)
