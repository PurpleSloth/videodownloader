# Portable Build Design

## Goal

Build a redistributable Windows portable folder for the Streamlit video downloader.
The folder must include Python runtime dependencies and bundled `ffmpeg.exe`/`ffprobe.exe`, while keeping private local data out of the packaged artifact.

## Chosen Approach

Use PyInstaller `onedir` packaging with a small launcher executable.
The launcher starts Streamlit against the bundled `streamlit_app.py`, sets the working directory to the portable folder, and lets Streamlit open the browser.

The portable folder layout is:

```text
VideoDownloaderPortable/
  VideoDownloader.exe
  _internal/
    streamlit_app.py
    bin/
      ffmpeg.exe
      ffprobe.exe
    ...
```

## Dependencies

Runtime Python dependencies come from `requirements.txt`.
The download backend is `yt-dlp[default]` with a lower bound matching the latest stable release verified on 2026-06-16: `2026.06.09`.

`ffmpeg` and `ffprobe` are bundled from the yt-dlp FFmpeg Builds release artifacts.
Deno/Node are not bundled in the first portable version because they significantly increase size and maintenance cost. The app still detects system JS runtimes and keeps the existing `remote_components` fallback for YouTube signature solving.

## App Changes

`streamlit_app.py` should detect bundled `ffmpeg` before checking environment variables or `PATH`.
The detection order is:

1. PyInstaller bundle directory: `sys._MEIPASS/bin/ffmpeg.exe`
2. Executable directory: `<portable folder>/bin/ffmpeg.exe`
3. `FFMPEG_PATH`
4. System `PATH`
5. Existing common Windows install paths

## Build Files

Add:

- `portable_launcher.py`: PyInstaller entry point that launches Streamlit.
- `VideoDownloaderPortable.spec`: PyInstaller `onedir` config, app icons, bundled app script, bundled ffmpeg binaries.
- `requirements-build.txt`: build-time dependencies.
- `scripts/download_ffmpeg.ps1`: downloads and stages `ffmpeg.exe` and `ffprobe.exe`.
- `build_portable.bat`: installs build dependencies, downloads ffmpeg if needed, and builds the portable folder.

## Privacy

Do not package cookies, browser profiles, `downloader_settings.json`, or downloaded media.
The portable app may create settings next to the executable at runtime, but those files are not part of the checked-in build inputs.

## Verification

Run Python compilation over changed Python files.
If build dependencies and network access are available, run `build_portable.bat` and check that `dist/VideoDownloaderPortable/VideoDownloader.exe` exists with bundled `ffmpeg.exe` and `ffprobe.exe`.
