# Portable Build Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a repeatable Windows portable-folder build for the Streamlit video downloader with bundled ffmpeg.

**Architecture:** Keep `streamlit_app.py` as the app entry point. Add a small PyInstaller launcher that starts Streamlit against the bundled app script, and configure PyInstaller `onedir` to include runtime package data plus `ffmpeg.exe` and `ffprobe.exe`.

**Tech Stack:** Python, Streamlit, yt-dlp, PyInstaller, Windows batch, PowerShell.

---

## Current Project Map

- `streamlit_app.py`: Streamlit UI, yt-dlp integration, ffmpeg/runtime detection.
- `requirements.txt`: runtime dependencies.
- `README.md`: install/run instructions.
- `video_downloader_icon.ico` / `video_downloader_icon.png`: app assets.

## Target File Structure

- Modify: `streamlit_app.py`
- Modify: `requirements.txt`
- Modify: `README.md`
- Create: `portable_launcher.py`
- Create: `VideoDownloaderPortable.spec`
- Create: `requirements-build.txt`
- Create: `scripts/download_ffmpeg.ps1`
- Create: `build_portable.bat`

### Task 1: Detect Bundled ffmpeg

- [ ] Import `sys` in `streamlit_app.py`.
- [ ] Add helper logic in `detect_ffmpeg_location()` to check `sys._MEIPASS/bin/ffmpeg.exe`.
- [ ] Add fallback check for `<sys.executable parent>/bin/ffmpeg.exe`.
- [ ] Keep existing `FFMPEG_PATH`, `PATH`, and common Windows path checks unchanged after bundled checks.
- [ ] Run `python -m compileall streamlit_app.py`.

### Task 2: Add Portable Launcher

- [ ] Create `portable_launcher.py`.
- [ ] Resolve bundle directory via `sys._MEIPASS` when frozen.
- [ ] Change working directory to the executable directory when frozen.
- [ ] Set `sys.argv` to run `streamlit run <bundle>/streamlit_app.py --server.headless=false`.
- [ ] Call `streamlit.web.cli.main()`.
- [ ] Run `python -m compileall portable_launcher.py`.

### Task 3: Add PyInstaller Build Config

- [ ] Create `VideoDownloaderPortable.spec`.
- [ ] Include `streamlit_app.py`, icons, Streamlit data, yt-dlp data, and package metadata.
- [ ] Add binaries from `vendor/ffmpeg/bin/ffmpeg.exe` and `vendor/ffmpeg/bin/ffprobe.exe`.
- [ ] Set executable name to `VideoDownloader`.
- [ ] Use `video_downloader_icon.ico`.

### Task 4: Add ffmpeg Fetch and Build Scripts

- [ ] Create `scripts/download_ffmpeg.ps1`.
- [ ] Download `ffmpeg-master-latest-win64-gpl.zip` from `yt-dlp/FFmpeg-Builds`.
- [ ] Extract only `ffmpeg.exe` and `ffprobe.exe` into `vendor/ffmpeg/bin`.
- [ ] Create `requirements-build.txt` with runtime requirements plus PyInstaller.
- [ ] Create `build_portable.bat` to install dependencies, stage ffmpeg, run PyInstaller, and print `dist\VideoDownloaderPortable`.

### Task 5: Update Docs and Runtime Dependency

- [ ] Update `requirements.txt` to use `yt-dlp[default]>=2026.06.09`.
- [ ] Document latest verified yt-dlp release in `README.md`.
- [ ] Add portable build instructions.
- [ ] State that cookies/settings/downloads are not packaged.

### Task 6: Verify

- [ ] Run `python -m compileall streamlit_app.py portable_launcher.py`.
- [ ] Run `git diff --stat`.
- [ ] If dependencies/network are available, run `build_portable.bat`.
- [ ] Confirm portable output path and any build limitations.

## Self-Review

- Spec coverage: all accepted requirements are covered: portable folder, bundled ffmpeg, no bundled Deno, current yt-dlp lower bound, privacy-sensitive files excluded.
- Placeholder scan: no placeholder tasks or deferred implementation steps.
- Type consistency: file names and function names match the current project.
