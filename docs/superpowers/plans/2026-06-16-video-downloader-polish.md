# Video Downloader Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `video_downloader` easier to run, safer to maintain, and ready for small iterative improvements.

**Architecture:** Keep the current Streamlit app as the user-facing entry point, then extract pure helper logic only where it enables tests. Avoid changing download behavior until tests protect the existing selectors, settings, and path handling.

**Tech Stack:** Python, Streamlit, yt-dlp, python-dotenv, uv, Windows bat launcher.

---

## Current Project Map

- `streamlit_app.py`: Streamlit UI, yt-dlp integration, settings persistence, format selection, download flow.
- `requirements.txt`: Runtime dependencies only.
- `README.md`: Basic install, launch, cookies, and format-selection notes.
- `start_video_downloader.bat`: Windows launcher using `.venv` if available, otherwise `uv run`.
- `video_downloader_icon.png` / `video_downloader_icon.ico`: App shortcut assets.
- `AGENTS.md`: Local agent guidance.

## Recommended File Structure

- Keep: `streamlit_app.py` as the app entry point.
- Create: `tests/test_helpers.py` for pure helper tests.
- Optional later: split helpers into `video_downloader/helpers.py` only after tests exist and only if `streamlit_app.py` becomes painful to edit.
- Create: `.gitignore` for local settings, cookies, virtualenvs, caches, and downloaded artifacts.
- Create: `.env.example` documenting optional environment variables without secrets.
- Consider: `pyproject.toml` after the project has test/dev tooling decisions.

### Task 1: Add Git Hygiene Files

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Modify: `README.md`

- [ ] **Step 1: Create `.gitignore`**

```gitignore
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
.ruff_cache/
.env
cookies.txt
downloader_settings.json
downloads/
*.part
*.ytdl
*.mp4
*.m4a
*.mp3
*.webm
```

- [ ] **Step 2: Create `.env.example`**

```dotenv
YTDLP_COOKIES_FILE=
FFMPEG_PATH=
HTTPS_PROXY=
HTTP_PROXY=
```

- [ ] **Step 3: Update `README.md`**

Add a short "Local files" section explaining that `.env`, `cookies.txt`, and `downloader_settings.json` are private local files and should not be committed.

- [ ] **Step 4: Verify status**

Run: `git status --short`

Expected: only `.gitignore`, `.env.example`, and `README.md` changed.

### Task 2: Add Focused Helper Tests

**Files:**
- Create: `tests/test_helpers.py`
- Modify: `requirements.txt` or create a dev dependency note in `README.md`

- [ ] **Step 1: Add test dependencies**

Prefer a small dev install command in README first:

```bash
uv pip install pytest
```

If a `pyproject.toml` is introduced later, move `pytest` into a dev dependency group there.

- [ ] **Step 2: Test pure formatting and selector helpers**

```python
from streamlit_app import build_video_format_selector, find_closest_quality, format_bytes, looks_like_netscape_cookies


def test_format_bytes_uses_binary_units():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1024) == "1.0 KB"
    assert format_bytes(1024 * 1024) == "1.0 MB"


def test_build_video_format_selector_for_best():
    assert build_video_format_selector("best") == "bestvideo+bestaudio/best/bv*+ba/b"


def test_build_video_format_selector_for_height():
    selector = build_video_format_selector("720p")
    assert "height<=720" in selector
    assert "height>=720" in selector
    assert selector.endswith("bv*+ba/b")


def test_find_closest_quality():
    assert find_closest_quality("1080p", [720, 480]) == "720p"
    assert find_closest_quality("best", [720]) is None
    assert find_closest_quality("720p", []) is None


def test_looks_like_netscape_cookies():
    text = ".youtube.com\tTRUE\t/\tFALSE\t0\tSID\tvalue"
    assert looks_like_netscape_cookies(text)
    assert not looks_like_netscape_cookies("SID=value")
```

- [ ] **Step 3: Run tests**

Run: `python -m pytest tests/test_helpers.py -q`

Expected: all tests pass without launching Streamlit.

### Task 3: Clarify Run Documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add quick-start commands**

Document these commands:

```bash
uv venv
uv pip install -r requirements.txt
uv run streamlit run streamlit_app.py
```

- [ ] **Step 2: Add Windows launcher note**

Explain that `start_video_downloader.bat` runs from the project directory and prefers `.venv\Scripts\python.exe` when available.

- [ ] **Step 3: Add troubleshooting**

Cover `ffmpeg`, JS runtime availability, cookies, proxy, and the "get real formats first" workflow.

### Task 4: Optional Code Organization Pass

**Files:**
- Create: `video_downloader/__init__.py`
- Create: `video_downloader/helpers.py`
- Modify: `streamlit_app.py`
- Modify: `tests/test_helpers.py`

- [ ] **Step 1: Move pure helpers only**

Move these functions unchanged into `video_downloader/helpers.py`:

```python
format_bytes
build_video_format_selector
find_closest_quality
looks_like_netscape_cookies
detect_system_proxy
detect_ffmpeg_location
detect_js_runtimes
```

- [ ] **Step 2: Update imports in `streamlit_app.py`**

Import the moved helpers from `video_downloader.helpers`.

- [ ] **Step 3: Update tests**

Import helper functions from `video_downloader.helpers` instead of `streamlit_app`.

- [ ] **Step 4: Run verification**

Run:

```bash
python -m pytest tests/test_helpers.py -q
python -m compileall streamlit_app.py video_downloader
```

Expected: tests pass and compileall reports success.

## Execution Order

1. Do Task 1 first because it protects private local files.
2. Do Task 2 before behavior changes.
3. Do Task 3 after the exact commands are verified locally.
4. Do Task 4 only if the user wants code cleanup after tests are in place.

## Self-Review

- Spec coverage: covers README, dependencies, launch, tests, structure, git hygiene, and local agent instructions.
- Placeholder scan: no `TBD`/`TODO` placeholders; optional work is explicitly scoped.
- Type consistency: proposed helper names match existing functions in `streamlit_app.py`.
