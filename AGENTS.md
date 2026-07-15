# Notes for Agents

- Work only inside this project unless the user explicitly expands the scope.
- This is a standalone git project; check `git status` before and after edits.
- Main entry point: `streamlit_app.py`.
- Run locally with `uv run streamlit run streamlit_app.py` or `start_video_downloader.bat` on Windows.
- Treat cookies, browser profiles, `downloader_settings.json`, and downloaded media paths as local/private data.
- Do not delete downloads, cookies, settings, or icon assets without explicit confirmation.
