#!/usr/bin/env python3
"""
Simple YouTube downloader web app (Streamlit + yt-dlp).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from copy import deepcopy
from pathlib import Path

import streamlit as st
import yt_dlp
from dotenv import load_dotenv
from yt_dlp.utils import DownloadCancelled


def application_dir() -> Path:
    """Return the directory where portable runtime files should live."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


DEFAULT_DOWNLOAD_DIR = str(Path.home() / "Downloads" / "YouTube")
DEFAULT_COOKIES_FILE = str(application_dir() / "cookies.txt")
SETTINGS_FILE = Path("downloader_settings.json")
BROWSER_OPTIONS = ["(не использовать)", "chrome", "firefox", "edge", "brave", "opera", "chromium", "safari"]


def detect_system_proxy() -> str:
    """Return proxy URL from environment variables, if set."""
    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = os.getenv(var, "").strip()
        if val:
            return val
    return ""


class YdlLogger:
    """Collect yt-dlp log messages for Streamlit output."""

    def __init__(self) -> None:
        self.messages: list[str] = []

    def debug(self, msg: str) -> None:
        if msg and not msg.startswith("[debug] "):
            self.messages.append(msg)

    def info(self, msg: str) -> None:
        if msg:
            self.messages.append(msg)

    def warning(self, msg: str) -> None:
        self.messages.append(f"WARNING: {msg}")

    def error(self, msg: str) -> None:
        self.messages.append(f"ERROR: {msg}")


def detect_ffmpeg_location() -> str | None:
    """Return ffmpeg location accepted by yt-dlp, if available."""
    bundled_roots = []
    bundle_dir = getattr(sys, "_MEIPASS", "")
    if bundle_dir:
        bundled_roots.append(Path(bundle_dir))
    if getattr(sys, "frozen", False):
        bundled_roots.append(Path(sys.executable).resolve().parent)

    for root in bundled_roots:
        bundled_candidate = root / "bin" / "ffmpeg.exe"
        if bundled_candidate.is_file():
            return str(bundled_candidate.parent)

    env_path = os.getenv("FFMPEG_PATH", "").strip()
    if env_path:
        env_candidate = Path(env_path)
        if env_candidate.is_file():
            return str(env_candidate.parent)
        if env_candidate.is_dir():
            exe_in_dir = env_candidate / "ffmpeg.exe"
            if exe_in_dir.is_file():
                return str(env_candidate)

    ffmpeg_path = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
    if ffmpeg_path and Path(ffmpeg_path).is_file():
        return str(Path(ffmpeg_path).parent)

    candidates = [
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
        Path(r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"),
        Path(r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate.parent)

    return None


def format_bytes(num_bytes: float | int | None) -> str:
    if not num_bytes:
        return "0 B"
    value = float(num_bytes)
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    while value >= 1024 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    return f"{value:.1f} {units[idx]}"


def detect_js_runtimes() -> dict | None:
    """Detect available JS runtimes for yt-dlp challenge solving."""
    bundled_roots = []
    bundle_dir = getattr(sys, "_MEIPASS", "")
    if bundle_dir:
        bundled_roots.append(Path(bundle_dir))
    if getattr(sys, "frozen", False):
        bundled_roots.append(Path(sys.executable).resolve().parent)
    bundled_roots.append(Path(__file__).resolve().parent)

    for root in bundled_roots:
        for runtime, candidates in {
            "node": ["node.exe", "node"],
            "deno": ["deno.exe", "deno"],
            "quickjs": ["qjs.exe", "qjs", "quickjs.exe", "quickjs"],
        }.items():
            for candidate in candidates:
                runtime_path = root / "bin" / candidate
                if runtime_path.is_file():
                    return {runtime: {"path": str(runtime_path)}}

    runtime_bins = {
        "node": ["node", "node.exe"],
        "deno": ["deno", "deno.exe"],
        "bun": ["bun", "bun.exe"],
        "quickjs": ["qjs", "qjs.exe", "quickjs", "quickjs.exe"],
    }
    runtimes: dict[str, dict[str, str]] = {}
    for runtime, candidates in runtime_bins.items():
        for candidate in candidates:
            runtime_path = shutil.which(candidate)
            if runtime_path:
                runtimes[runtime] = {"path": runtime_path}
                break
    return runtimes or None


def build_video_format_selector(quality: str) -> str:
    if quality == "best":
        return "bestvideo+bestaudio/best/bv*+ba/b"

    height = quality.replace("p", "")
    return (
        f"bv*[height<={height}]+ba/"
        f"b[height<={height}]/"
        f"bv*[height>={height}]+ba/"
        f"b[height>={height}]/"
        "bv*+ba/b"
    )


def get_available_video_heights(
    url: str,
    cookies_file: str,
    proxy: str = "",
    cookies_from_browser: str = "",
) -> list[int]:
    """Fetch available video heights for a URL."""
    js_runtimes = detect_js_runtimes()
    info_opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "ignore_no_formats_error": True,
        "socket_timeout": 30,
        "remote_components": ["ejs:github"],
        "extractor_args": {"youtube": {"player_client": ["web_creator", "tv", "web"]}},
    }
    if js_runtimes:
        info_opts["js_runtimes"] = js_runtimes
    if cookies_file:
        info_opts["cookiefile"] = cookies_file
    if proxy:
        info_opts["proxy"] = proxy
    if cookies_from_browser:
        info_opts["cookiesfrombrowser"] = (cookies_from_browser,)

    with yt_dlp.YoutubeDL(info_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    formats = (info or {}).get("formats") or []
    heights = {
        int(fmt.get("height"))
        for fmt in formats
        if fmt.get("height") and fmt.get("vcodec") not in (None, "none")
    }
    return sorted(heights, reverse=True)


def find_closest_quality(requested_quality: str, available_heights: list[int]) -> str | None:
    """Return closest quality label like '720p' for requested '1080p'."""
    if requested_quality == "best" or not requested_quality.endswith("p") or not available_heights:
        return None
    requested_height = int(requested_quality.replace("p", ""))
    closest_height = min(available_heights, key=lambda x: abs(x - requested_height))
    return f"{closest_height}p"


def _has_real_video_formats(formats: list[dict]) -> bool:
    """Return True if the format list contains at least one real video stream."""
    return any(
        fmt.get("vcodec") not in (None, "none") for fmt in formats
    )


def fetch_video_format_choices(
    url: str,
    cookies_file: str,
    proxy: str = "",
    cookies_from_browser: str = "",
) -> tuple[list[dict], dict]:
    """Return selectable real video format choices from yt-dlp metadata."""
    js_runtimes = detect_js_runtimes()
    common_opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "ignore_no_formats_error": True,
        "socket_timeout": 30,
        # ejs:github — скачать EJS-скрипты с GitHub если yt-dlp-ejs не установлен
        # ejs:npm работает только с deno/bun, не с node
        "remote_components": ["ejs:github"],
    }
    if js_runtimes:
        common_opts["js_runtimes"] = js_runtimes
    if proxy:
        common_opts["proxy"] = proxy

    # Базовые опции с cookies (для web-клиентов)
    base_with_cookies = dict(common_opts)
    if cookies_file:
        base_with_cookies["cookiefile"] = cookies_file
    if cookies_from_browser:
        base_with_cookies["cookiesfrombrowser"] = (cookies_from_browser,)

    # Базовые опции без cookies (android/ios не поддерживают cookies — yt-dlp их пропускает)
    base_no_cookies = dict(common_opts)

    # Профили: "_nc": True = использовать base_no_cookies
    profiles: list[dict] = [
        {"extractor_args": {"youtube": {"player_client": ["web_creator", "tv", "web"]}}},
        {"extractor_args": {"youtube": {"player_client": ["mweb", "web"]}}},
        {"_nc": True, "extractor_args": {"youtube": {"player_client": ["android"]}}},
        {"_nc": True, "extractor_args": {"youtube": {"player_client": ["ios"]}}},
        {},  # default fallback (with cookies)
        {"_nc": True},  # default fallback (without cookies)
    ]

    formats: list[dict] = []
    formats_profile: dict = {}
    last_info: dict = {}
    diag_lines: list[str] = []
    for profile in profiles:
        profile_options = deepcopy(profile)
        no_cookies = profile_options.pop("_nc", False)
        base_opts = base_no_cookies if no_cookies else base_with_cookies
        profile_clients = profile_options.get("extractor_args", {}).get("youtube", {}).get("player_client", ["default"])
        cookies_tag = "(no-cookies)" if no_cookies else "(cookies)"
        profile_label = "+".join(profile_clients) + cookies_tag
        logger = YdlLogger()
        try:
            info_opts = {**base_opts, **profile_options, "logger": logger}
            with yt_dlp.YoutubeDL(info_opts) as ydl:
                info = ydl.extract_info(url, download=False)
            candidate_info = info or {}
            candidate_formats = candidate_info.get("formats") or []
            n_video = sum(1 for f in candidate_formats if f.get("vcodec") not in (None, "none"))
            diag_lines.append(f"[{profile_label}] formats={len(candidate_formats)}, video={n_video}")
            if logger.messages:
                diag_lines.extend(f"  {m}" for m in logger.messages[-5:])
            if _has_real_video_formats(candidate_formats):
                last_info = candidate_info
                formats = candidate_formats
                formats_profile = {**deepcopy(profile_options), "_nc": no_cookies}
                break
            if not last_info:
                last_info = candidate_info
        except Exception as exc:
            err_str = str(exc)
            diag_lines.append(f"[{profile_label}] ERROR: {err_str[:200]}")
            if any(
                marker in err_str
                for marker in ("getaddrinfo", "Failed to resolve", "ConnectionRefused",
                               "Network is unreachable", "timed out", "ConnectTimeoutError",
                               "RemoteDisconnected", "SSLError")
            ):
                raise
            continue

    choices: list[dict] = []
    seen_selectors: set[str] = set()

    for fmt in formats:
        vcodec = fmt.get("vcodec", "none")
        if vcodec in (None, "none"):
            continue

        fmt_id = str(fmt.get("format_id", ""))
        if not fmt_id:
            continue
        height = fmt.get("height") or 0
        ext = fmt.get("ext") or "unknown"
        fps = fmt.get("fps") or 0
        acodec = fmt.get("acodec", "none")
        filesize = fmt.get("filesize") or fmt.get("filesize_approx") or 0
        size_mb = f"{filesize / 1024 / 1024:.1f}MB" if filesize else "size?"

        if acodec and acodec != "none":
            selector = f"{fmt_id}/best"
            label = f"{height}p | {ext} | video+audio | id={fmt_id} | {size_mb}"
        else:
            selector = f"{fmt_id}+bestaudio/best"
            label = f"{height}p | {ext} | video-only + bestaudio | id={fmt_id} | {size_mb}"

        if selector in seen_selectors:
            continue
        seen_selectors.add(selector)

        choices.append(
            {
                "label": label,
                "selector": selector,
                "height": int(height) if height else 0,
                "fps": int(fps) if fps else 0,
                "has_audio": bool(acodec and acodec != "none"),
                "profile_options": deepcopy(formats_profile),
            }
        )

    choices.sort(key=lambda x: (x["height"], x["fps"], int(x["has_audio"])), reverse=True)
    total_formats = len(formats)
    video_formats = sum(1 for fmt in formats if fmt.get("vcodec") not in (None, "none"))
    audio_formats = sum(1 for fmt in formats if fmt.get("acodec") not in (None, "none"))
    image_like = sum(
        1
        for fmt in formats
        if fmt.get("vcodec") in (None, "none") and fmt.get("acodec") in (None, "none")
    )
    stats = {
        "total": total_formats,
        "video": video_formats,
        "audio": audio_formats,
        "image_like": image_like,
        "title": last_info.get("title", ""),
        "diag": diag_lines,
        "ytdlp_version": yt_dlp.version.__version__,
    }
    return choices[:80], stats


def create_ydl_options(
    output_dir: str,
    mode: str,
    quality: str,
    audio_bitrate: str,
    cookies_file: str,
    logger: YdlLogger,
    selected_format_selector: str | None = None,
    selected_format_profile: dict | None = None,
    relaxed: bool = False,
    proxy: str = "",
    cookies_from_browser: str = "",
    progress_hook=None,
    postprocessor_hook=None,
):
    ydl_opts = {
        "outtmpl": str(Path(output_dir) / "%(title)s.%(ext)s"),
        "noplaylist": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
        "logger": logger,
        "merge_output_format": "mp4",
        "remote_components": ["ejs:github"],
    }

    ffmpeg_location = detect_ffmpeg_location()
    if ffmpeg_location:
        ydl_opts["ffmpeg_location"] = ffmpeg_location
    else:
        logger.warning("FFmpeg not found in PATH. Merging/conversion may fail.")

    if cookies_file:
        ydl_opts["cookiefile"] = cookies_file

    if proxy:
        ydl_opts["proxy"] = proxy

    if cookies_from_browser:
        ydl_opts["cookiesfrombrowser"] = (cookies_from_browser,)

    js_runtimes = detect_js_runtimes()
    if js_runtimes:
        logger.info(f"JS runtime available: {', '.join(js_runtimes.keys())}")
        ydl_opts["js_runtimes"] = js_runtimes
    else:
        logger.warning("No JS runtime found (node/deno/bun/qjs). YouTube may expose fewer formats.")

    if relaxed:
        ydl_opts["extractor_args"] = {"youtube": {"player_client": ["android", "ios", "tv", "web"]}}

    if selected_format_profile:
        profile_options = deepcopy(selected_format_profile)
        no_cookies = profile_options.pop("_nc", False)
        ydl_opts.update(profile_options)
        if no_cookies:
            ydl_opts.pop("cookiefile", None)
            ydl_opts.pop("cookiesfrombrowser", None)

    if mode == "audio":
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": audio_bitrate,
            }
        ]
    else:
        if selected_format_selector:
            ydl_opts["format"] = selected_format_selector
        else:
            ydl_opts["format"] = "best/bv*+ba/b" if relaxed else build_video_format_selector(quality)

    if progress_hook is not None:
        ydl_opts["progress_hooks"] = [progress_hook]
    if postprocessor_hook is not None:
        ydl_opts["postprocessor_hooks"] = [postprocessor_hook]

    return ydl_opts


def read_cookies_text(path: str) -> str:
    cookies_path = Path(path)
    if not cookies_path.exists():
        return ""
    try:
        return cookies_path.read_text(encoding="utf-8")
    except Exception:
        return ""


def looks_like_netscape_cookies(text: str) -> bool:
    rows = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    if not rows:
        return False
    return any(len(row.split("\t")) >= 7 for row in rows)


def get_effective_cookies_file(cookies_file: str, cookies_text: str) -> str:
    """Возвращает путь к файлу cookies: из файла, если указан и существует, иначе из текста во временный файл."""
    path = (cookies_file or "").strip()
    if path and Path(path).exists():
        return path
    text = (cookies_text or "").strip()
    if text and looks_like_netscape_cookies(text):
        f = tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        )
        f.write(text + "\n")
        f.close()
        return f.name
    return ""


def load_settings() -> dict:
    if not SETTINGS_FILE.exists():
        return {}
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(settings: dict) -> None:
    SETTINGS_FILE.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    load_dotenv()

    if "_settings_initialized" not in st.session_state:
        loaded = load_settings()
        default_cookies_file = DEFAULT_COOKIES_FILE if Path(DEFAULT_COOKIES_FILE).is_file() else ""
        st.session_state["cookies_file"] = loaded.get(
            "cookies_file",
            os.getenv("YTDLP_COOKIES_FILE", "").strip() or default_cookies_file,
        )
        st.session_state["cookies_text"] = loaded.get(
            "cookies_text",
            read_cookies_text(st.session_state["cookies_file"]),
        )
        st.session_state["url"] = loaded.get("url", "")
        st.session_state["mode"] = loaded.get("mode", "video")
        st.session_state["output_dir"] = loaded.get("output_dir", DEFAULT_DOWNLOAD_DIR)
        st.session_state["quality"] = loaded.get("quality", "720p")
        st.session_state["audio_bitrate"] = loaded.get("audio_bitrate", "192")
        st.session_state["video_format_options"] = loaded.get("video_format_options", [])
        st.session_state["video_format_selected"] = loaded.get("video_format_selected", "")
        st.session_state["video_formats_url"] = loaded.get("video_formats_url", "")
        st.session_state["proxy"] = loaded.get("proxy", detect_system_proxy())
        st.session_state["cookies_from_browser"] = loaded.get("cookies_from_browser", BROWSER_OPTIONS[0])
        st.session_state["_settings_initialized"] = True

    st.set_page_config(page_title="YouTube Downloader", page_icon="🎬", layout="centered")
    st.title("🎬 YouTube Downloader")
    st.caption("Скачивание видео/аудио через yt-dlp в пару кликов")

    with st.container():
        st.subheader("Укажи что ты хочешь скачать и куда сохранить скачанное")
        url = st.text_input("Ссылка на видео", key="url", placeholder="https://www.youtube.com/watch?v=...")

        col1, col2 = st.columns(2)
        with col1:
            mode = st.radio("Режим", options=["video", "audio"], key="mode", horizontal=True)
        with col2:
            output_dir = st.text_input("Папка загрузки", key="output_dir")

    st.divider()
    with st.container():
        st.subheader("Cookies для видео, которые требует YouTube")
        cookies_file = st.text_input(
            "Cookies file (если требуется)",
            key="cookies_file",
            placeholder="C:\\path\\to\\cookies.txt",
            help="Путь к файлу cookies. Если файла нет, вставьте cookies ниже — они сохранятся при скачивании.",
        ).strip()

        cookies_text = st.text_area(
            "Cookies text (Netscape)",
            key="cookies_text",
            height=180,
            placeholder="# Netscape HTTP Cookie File ...",
            help="Вставьте cookies в формате Netscape. При скачивании они сохранятся в указанный выше файл.",
        )
        st.caption(
            'Установи плагин, открой его на странице с видео, нажми кнопку Copy и вставь куки в это поле. Ссылка на плагин: [Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)'
        )

        browser_selected = st.selectbox(
            "Cookies из браузера",
            options=BROWSER_OPTIONS,
            key="cookies_from_browser",
            help="Извлечь cookies напрямую из установленного браузера (рекомендуется при проблемах с форматами). "
                 "Браузер должен быть установлен и открыт с залогиненым YouTube.",
        )
        cookies_from_browser = "" if browser_selected == BROWSER_OPTIONS[0] else browser_selected

        proxy = st.text_input(
            "Proxy (опционально)",
            key="proxy",
            placeholder="http://127.0.0.1:7890",
            help="HTTP/SOCKS proxy для yt-dlp. Автозаполняется из HTTPS_PROXY/HTTP_PROXY env-переменных. "
                 "Нужен если браузер работает через VPN/proxy, а Python-процесс — нет.",
        ).strip()

    effective_cookies_file = get_effective_cookies_file(cookies_file, cookies_text)

    quality = st.session_state.get("quality", "720p")
    audio_bitrate = st.session_state.get("audio_bitrate", "192")
    selected_format_selector = ""
    selected_format_profile: dict = {}

    st.divider()
    with st.container():
        st.subheader("Выбери доступный для этого видео формат")
        if mode == "video":
            url_ok_for_formats = (url or "").strip().startswith(("http://", "https://"))
            if st.button(
                "📋 Получить реальные форматы",
                use_container_width=True,
                disabled=not url_ok_for_formats,
            ):
                if not url.startswith(("http://", "https://")):
                    st.error("Сначала укажите корректный URL.")
                else:
                    try:
                        format_choices, format_stats = fetch_video_format_choices(
                            url, effective_cookies_file, proxy, cookies_from_browser
                        )
                        if not format_choices:
                            js_runtimes = detect_js_runtimes()
                            js_info = f"JS runtime: {', '.join(js_runtimes.keys())}" if js_runtimes else "JS runtime: не найден"
                            st.error(
                                f"Видео форматы не найдены. "
                                f"(total={format_stats['total']}, video={format_stats['video']}, "
                                f"audio={format_stats['audio']}, image_like={format_stats['image_like']})  \n"
                                f"yt-dlp {format_stats.get('ytdlp_version', '?')} | {js_info}"
                            )
                            diag_text = "\n".join(format_stats.get("diag", []))
                            ejs_failed = "Signature solving failed" in diag_text or "n challenge solving failed" in diag_text
                            age_restricted = "age-restricted" in diag_text or "Sign in to confirm your age" in diag_text
                            bot_check = "Sign in to confirm you" in diag_text and "not a bot" in diag_text
                            if ejs_failed:
                                st.warning(
                                    "**EJS challenge solver не установлен.**  \n"
                                    "yt-dlp не может расшифровать подписи YouTube без пакета `yt-dlp-ejs`.  \n\n"
                                    "Выполните в терминале:  \n"
                                    "```\npip install -U \"yt-dlp[default]\"\n```\n"
                                    "После установки перезапустите Streamlit и попробуйте снова.  \n\n"
                                    "Если не помогло — установите Deno (рекомендуется вместо Node): "
                                    "[deno.com](https://deno.com/)"
                                )
                            if age_restricted and not ejs_failed:
                                st.warning(
                                    "Видео с ограничением по возрасту. "
                                    "Выберите браузер в поле **'Cookies из браузера'** (Chrome/Edge) — "
                                    "тот, в котором вы залогинены в YouTube."
                                )
                            if bot_check:
                                if effective_cookies_file or cookies_from_browser:
                                    st.warning(
                                        "YouTube отклонил переданные cookies. Экспортируйте свежий cookies.txt "
                                        "из браузера с активным входом в YouTube или выберите браузер заново."
                                    )
                                else:
                                    st.warning(
                                        "Для этого видео или текущего IP YouTube требует авторизацию. "
                                        "Добавьте свежий cookies.txt либо выберите браузер с активным входом."
                                    )
                            if format_stats.get("diag"):
                                with st.expander("Диагностика (все профили)"):
                                    st.code("\n".join(format_stats["diag"]))
                        st.session_state["video_format_options"] = format_choices
                        st.session_state["video_formats_url"] = url
                        if format_choices:
                            st.session_state["video_format_selected"] = format_choices[0]["label"]
                    except Exception as fmt_exc:
                        st.error(f"Не удалось получить форматы: {fmt_exc}")

            format_options = st.session_state.get("video_format_options", [])
            if st.session_state.get("video_formats_url") != url:
                format_options = []
                st.session_state["video_format_options"] = []
                st.session_state["video_format_selected"] = ""
                st.session_state["video_formats_url"] = url

            if format_options:
                selected_label = st.selectbox(
                    "Реальные форматы видео",
                    options=[item["label"] for item in format_options],
                    key="video_format_selected",
                )
                selected_format = next((item for item in format_options if item["label"] == selected_label), None)
                selected_format_selector = selected_format["selector"] if selected_format else ""
                selected_format_profile = selected_format.get("profile_options", {}) if selected_format else {}
            else:
                st.info("Нажмите 'Получить реальные форматы', затем выберите нужный.")
        else:
            bitrate_options = ["96", "128", "192", "256", "320"]
            if audio_bitrate not in bitrate_options:
                audio_bitrate = "192"
            audio_bitrate = st.selectbox("Битрейт MP3", options=bitrate_options, key="audio_bitrate")

    st.divider()
    save_settings(
        {
            "cookies_file": cookies_file,
            "cookies_text": cookies_text,
            "cookies_from_browser": st.session_state.get("cookies_from_browser", BROWSER_OPTIONS[0]),
            "proxy": proxy,
            "url": url,
            "mode": mode,
            "output_dir": output_dir,
            "quality": st.session_state.get("quality", "720p"),
            "audio_bitrate": st.session_state.get("audio_bitrate", "192"),
            "video_format_options": st.session_state.get("video_format_options", []),
            "video_format_selected": st.session_state.get("video_format_selected", ""),
            "video_formats_url": st.session_state.get("video_formats_url", ""),
        }
    )

    url_ok = (url or "").strip().startswith(("http://", "https://"))
    format_ok = bool(selected_format_selector) if mode == "video" else True
    download_disabled = not url_ok or not format_ok

    action_col1, action_col2 = st.columns(2)
    with action_col1:
        download_btn = st.button(
            "⬇️ Скачать",
            type="primary",
            use_container_width=True,
            disabled=download_disabled,
        )
    with action_col2:
        cancel_btn = st.button("⛔ Отменить", use_container_width=True)

    if cancel_btn:
        st.session_state["cancel_requested"] = True
        st.warning("Запрошена отмена. Если загрузка уже идет, дождитесь ближайшего обновления прогресса.")

    if not download_btn:
        return

    if not url.startswith(("http://", "https://")):
        st.error("Введите корректный URL.")
        return

    if mode == "video" and not selected_format_selector:
        st.error("Для видео сначала получите реальные форматы и выберите один из них.")
        return

    # Cookies: если указан файл — используем его (файл должен существовать); если только текст — используем текст (временный файл)
    has_cookies_file = bool((cookies_file or "").strip())
    if has_cookies_file and not Path(cookies_file).exists():
        st.warning(
            "Файл cookies не найден. Приложение продолжит без него; при необходимости "
            "укажите свежий cookies.txt или вставьте cookies в формате Netscape."
        )

    # Empty or "." would use current dir and can cause PermissionError on Windows
    _out = (output_dir or "").strip()
    effective_output_dir = DEFAULT_DOWNLOAD_DIR if _out in ("", ".") else _out

    Path(effective_output_dir).mkdir(parents=True, exist_ok=True)
    logger = YdlLogger()
    progress_placeholder = st.empty()
    progress_text = st.empty()
    progress_bar = st.progress(0)
    progress_state = {"last_percent": -1.0, "last_update": 0.0, "phase": "Скачивание"}
    st.session_state["cancel_requested"] = False

    def set_progress_phase(phase: str) -> None:
        progress_state["phase"] = phase
        progress_text.info(f"{phase}...")

    def progress_hook(data: dict) -> None:
        if st.session_state.get("cancel_requested"):
            raise DownloadCancelled("Cancelled by user")

        status = data.get("status")
        now = time.time()
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes", 0)
            speed = data.get("speed")
            eta = data.get("eta")
            percent = (downloaded * 100.0 / total) if total else 0.0

            # Throttle UI updates to reduce flicker/load
            if (
                percent - progress_state["last_percent"] >= 0.5
                or now - progress_state["last_update"] >= 0.5
            ):
                progress_state["last_percent"] = percent
                progress_state["last_update"] = now
                progress_bar.progress(max(0, min(100, int(percent))))
                speed_str = f"{format_bytes(speed)}/s" if speed else "?"
                eta_str = f"{int(eta)}s" if eta is not None else "?"
                progress_placeholder.caption(
                    f"{progress_state['phase']}: {percent:.1f}% | "
                    f"{format_bytes(downloaded)} / {format_bytes(total)} | "
                    f"speed: {speed_str} | eta: {eta_str}"
                )
        elif status == "finished":
            progress_bar.progress(100)
            filename = Path(data.get("filename", "")).name
            progress_state["phase"] = "Постобработка"
            progress_placeholder.caption(f"{progress_state['phase']}: файл загружен: {filename}")
        elif status == "error":
            progress_placeholder.caption(f"{progress_state['phase']}: ошибка во время загрузки")

    def postprocessor_hook(data: dict) -> None:
        if st.session_state.get("cancel_requested"):
            raise DownloadCancelled("Cancelled by user")
        status = data.get("status")
        pp_name = data.get("postprocessor", "postprocessing")
        if status in ("started", "processing"):
            progress_text.info(f"Постобработка: {pp_name}...")
        elif status == "finished":
            progress_text.info("Постобработка завершена.")

    with st.spinner("Скачивание..."):
        try:
            set_progress_phase("Основная попытка")
            ydl_opts = create_ydl_options(
                output_dir=effective_output_dir,
                mode=mode,
                quality=quality,
                audio_bitrate=audio_bitrate,
                cookies_file=effective_cookies_file,
                logger=logger,
                selected_format_selector=selected_format_selector,
                selected_format_profile=selected_format_profile,
                proxy=proxy,
                cookies_from_browser=cookies_from_browser,
                progress_hook=progress_hook,
                postprocessor_hook=postprocessor_hook,
            )
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            st.success(f"Готово. Файл сохранен в: {effective_output_dir}")
        except Exception as exc:
            error_text = str(exc)
            retryable = (
                "Requested format is not available" in error_text
                or "Only images are available for download" in error_text
                or "n challenge solving failed" in error_text
            )
            if retryable:
                # Retry #1: choose closest available quality (video mode only)
                if mode == "video" and quality != "best" and "Requested format is not available" in error_text:
                    try:
                        heights = get_available_video_heights(url, effective_cookies_file, proxy, cookies_from_browser)
                        closest_quality = find_closest_quality(quality, heights)
                        if closest_quality and closest_quality != quality:
                            logger.warning(
                                f"Requested quality {quality} is unavailable. Retrying with closest: {closest_quality}"
                            )
                            set_progress_phase(f"Повтор с ближайшим качеством {closest_quality}")
                            progress_bar.progress(0)
                            progress_state["last_percent"] = -1.0
                            nearest_opts = create_ydl_options(
                                output_dir=effective_output_dir,
                                mode=mode,
                                quality=closest_quality,
                                audio_bitrate=audio_bitrate,
                                cookies_file=effective_cookies_file,
                                logger=logger,
                                selected_format_selector=selected_format_selector,
                                selected_format_profile=selected_format_profile,
                                proxy=proxy,
                                cookies_from_browser=cookies_from_browser,
                                progress_hook=progress_hook,
                                postprocessor_hook=postprocessor_hook,
                            )
                            with yt_dlp.YoutubeDL(nearest_opts) as ydl:
                                ydl.download([url])
                            st.success(f"Готово (ближайшее качество {closest_quality}). Файл сохранен в: {effective_output_dir}")
                            if logger.messages:
                                st.subheader("Лог")
                                st.code("\n".join(logger.messages[-300:]))
                            return
                    except Exception as nearest_exc:
                        logger.warning(f"Closest-quality retry failed: {nearest_exc}")

                logger.warning("Primary download failed. Retrying with relaxed fallback profile...")
                try:
                    set_progress_phase("Fallback попытка")
                    progress_bar.progress(0)
                    progress_state["last_percent"] = -1.0
                    fallback_opts = create_ydl_options(
                        output_dir=effective_output_dir,
                        mode=mode,
                        quality=quality,
                        audio_bitrate=audio_bitrate,
                        cookies_file=effective_cookies_file,
                        logger=logger,
                        selected_format_selector=selected_format_selector,
                        selected_format_profile=selected_format_profile,
                        relaxed=True,
                        proxy=proxy,
                        cookies_from_browser=cookies_from_browser,
                        progress_hook=progress_hook,
                        postprocessor_hook=postprocessor_hook,
                    )
                    with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                        ydl.download([url])
                    st.success(f"Готово (fallback). Файл сохранен в: {effective_output_dir}")
                except DownloadCancelled:
                    st.warning("Скачивание отменено пользователем.")
                except Exception as fallback_exc:
                    st.error(f"Ошибка скачивания: {fallback_exc}")
                    if "n challenge solving failed" in str(fallback_exc):
                        st.warning(
                            "YouTube ограничил доступ к форматам. "
                            "Проверьте актуальность cookies и наличие JS runtime (node/deno)."
                        )
            elif isinstance(exc, DownloadCancelled):
                st.warning("Скачивание отменено пользователем.")
            else:
                st.error(f"Ошибка скачивания: {exc}")

    if logger.messages:
        st.subheader("Лог")
        st.code("\n".join(logger.messages[-300:]))


if __name__ == "__main__":
    main()
