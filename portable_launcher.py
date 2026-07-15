#!/usr/bin/env python3
"""Launch the bundled Streamlit app from a portable PyInstaller build."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")).resolve()
    return Path(__file__).resolve().parent


def runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def build_streamlit_args(app_path: Path) -> list[str]:
    return [
        "streamlit",
        "run",
        str(app_path),
        "--global.developmentMode=false",
        "--server.headless=false",
        "--server.port=8501",
        "--browser.serverAddress=localhost",
        "--browser.serverPort=8501",
        "--browser.gatherUsageStats=false",
    ]


def main() -> int:
    app_path = bundle_root() / "streamlit_app.py"
    if not app_path.is_file():
        raise FileNotFoundError(f"Bundled Streamlit app not found: {app_path}")

    os.chdir(runtime_root())
    sys.argv = build_streamlit_args(app_path)

    from streamlit.web import cli as streamlit_cli

    return streamlit_cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
