# -*- mode: python ; coding: utf-8 -*-

import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata


root = Path(SPECPATH)

datas = [
    (str(root / "video_downloader_icon.ico"), "."),
]
binaries = []
hiddenimports = []

node_path = shutil.which("node") or shutil.which("node.exe")
if node_path:
    binaries.append((node_path, "bin"))

for package_name in ("yt_dlp",):
    package_datas, package_binaries, package_hiddenimports = collect_all(package_name)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

for distribution_name in (
    "yt-dlp",
    "brotli",
    "certifi",
    "mutagen",
    "pycryptodomex",
    "requests",
    "urllib3",
    "websockets",
    "yt-dlp-ejs",
):
    try:
        datas += copy_metadata(distribution_name)
    except Exception:
        pass

a = Analysis(
    ["audio_downloader_mini.py"],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["streamlit", "pandas", "numpy", "pyarrow", "altair"],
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
    name="AudioDownloaderMini",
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
    icon=str(root / "video_downloader_icon.ico"),
)
