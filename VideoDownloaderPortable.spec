# -*- mode: python ; coding: utf-8 -*-

import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata


root = Path(SPECPATH)
ffmpeg_bin = root / "vendor" / "ffmpeg" / "bin"

datas = [
    (str(root / "streamlit_app.py"), "."),
    (str(root / "video_downloader_icon.png"), "."),
    (str(root / "video_downloader_icon.ico"), "."),
]
binaries = []
hiddenimports = []

node_path = shutil.which("node") or shutil.which("node.exe")
if not node_path:
    raise FileNotFoundError("node.exe is required to build the portable package")
binaries.append((node_path, "bin"))

for ffmpeg_name in ("ffmpeg.exe", "ffprobe.exe"):
    ffmpeg_path = ffmpeg_bin / ffmpeg_name
    if not ffmpeg_path.is_file():
        raise FileNotFoundError(
            f"{ffmpeg_path} is required. Run scripts\\download_ffmpeg.ps1 first."
        )
    binaries.append((str(ffmpeg_path), "bin"))

for package_name in ("streamlit", "yt_dlp", "yt_dlp_ejs", "dotenv"):
    package_datas, package_binaries, package_hiddenimports = collect_all(package_name)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

for distribution_name in (
    "streamlit",
    "yt-dlp",
    "python-dotenv",
    "altair",
    "blinker",
    "cachetools",
    "click",
    "gitpython",
    "numpy",
    "packaging",
    "pandas",
    "pillow",
    "protobuf",
    "pyarrow",
    "pydeck",
    "requests",
    "tenacity",
    "toml",
    "tornado",
    "typing-extensions",
    "watchdog",
    "yt-dlp-ejs",
):
    try:
        datas += copy_metadata(distribution_name)
    except Exception:
        pass

a = Analysis(
    ["portable_launcher.py"],
    pathex=[str(root)],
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
    [],
    exclude_binaries=True,
    name="VideoDownloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(root / "video_downloader_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="VideoDownloaderPortable",
)
