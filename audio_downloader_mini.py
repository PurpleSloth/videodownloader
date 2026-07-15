#!/usr/bin/env python3
"""Minimal audio-only downloader GUI."""

from __future__ import annotations

import queue
import shutil
import sys
import threading
import tkinter as tk
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import yt_dlp


DEFAULT_OUTPUT_DIR = Path.home() / "Downloads" / "YouTubeAudio"
CONTROL_MASK = 0x4
VK_V = 86


@dataclass(frozen=True)
class ResolvedAudioFormat:
    format_id: str
    profile_options: dict
    label: str


class MiniYdlLogger:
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


def is_valid_url(url: str) -> bool:
    return url.strip().startswith(("http://", "https://"))


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def find_local_cookies_file() -> Path | None:
    for candidate in (Path.cwd() / "cookies.txt", app_dir() / "cookies.txt"):
        if candidate.is_file():
            return candidate
    return None


def is_paste_shortcut(keysym: str, keycode: int, state: int) -> bool:
    has_control = bool(state & CONTROL_MASK)
    if not has_control:
        return False
    return keycode == VK_V or keysym.lower() in {"v", "м"}


def user_facing_error(error_text: str) -> str:
    if "Диагностика:" in error_text:
        return error_text
    if "Sign in to confirm you're not a bot" in error_text or "--cookies" in error_text:
        return (
            "YouTube просит cookies для этого видео.\n\n"
            "Положите файл cookies.txt рядом с AudioDownloaderMini.exe и запустите скачивание снова.\n"
            "Файл должен быть в формате Netscape cookies.txt."
        )
    if "Requested format is not available" in error_text:
        return (
            "Для этого видео не нашлось доступного аудиоформата в текущем ответе YouTube.\n\n"
            "Если видео открывается только после входа в аккаунт, положите свежий cookies.txt рядом "
            "с AudioDownloaderMini.exe и попробуйте снова."
        )
    return error_text


def _has_codec(value: object) -> bool:
    return value not in (None, "", "none")


def is_audio_only_format(fmt: dict) -> bool:
    return bool(fmt.get("format_id")) and _has_codec(fmt.get("acodec")) and not _has_codec(fmt.get("vcodec"))


def has_audio_format(fmt: dict) -> bool:
    return bool(fmt.get("format_id")) and _has_codec(fmt.get("acodec"))


def audio_bitrate(fmt: dict) -> float:
    for key in ("abr", "tbr"):
        value = fmt.get(key)
        if value:
            try:
                return float(value)
            except (TypeError, ValueError):
                continue
    return 0.0


def format_size(num_bytes: object) -> str:
    if not num_bytes:
        return "size?"
    try:
        value = float(num_bytes)
    except (TypeError, ValueError):
        return "size?"
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{value:.0f} B"
        value /= 1024.0
    return "size?"


def detect_js_runtimes() -> dict | None:
    bundled_roots: list[Path] = []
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


def select_audio_format(formats: list[dict], quality: str = "best") -> dict | None:
    candidates = [fmt for fmt in formats if is_audio_only_format(fmt)]
    if not candidates:
        return None

    sorted_candidates = sorted(
        candidates,
        key=lambda fmt: (
            audio_bitrate(fmt),
            int(fmt.get("filesize") or fmt.get("filesize_approx") or 0),
        ),
    )
    if quality == "small":
        return sorted_candidates[0]
    if quality == "balanced":
        with_bitrate = [fmt for fmt in sorted_candidates if audio_bitrate(fmt)]
        if with_bitrate:
            return min(with_bitrate, key=lambda fmt: abs(audio_bitrate(fmt) - 128.0))
        return sorted_candidates[len(sorted_candidates) // 2]
    return sorted_candidates[-1]


def build_audio_format_choices(formats: list[dict], profile_options: dict | None = None) -> list[dict]:
    choices: list[dict] = []
    seen_ids: set[str] = set()
    candidates = sorted(
        (fmt for fmt in formats if has_audio_format(fmt)),
        key=lambda fmt: (
            int(is_audio_only_format(fmt)),
            audio_bitrate(fmt),
            int(fmt.get("filesize") or fmt.get("filesize_approx") or 0),
        ),
        reverse=True,
    )
    for fmt in candidates:
        fmt_id = str(fmt.get("format_id") or "")
        if not fmt_id or fmt_id in seen_ids:
            continue
        seen_ids.add(fmt_id)
        bitrate = audio_bitrate(fmt)
        bitrate_label = f"~{bitrate:g} kbps" if bitrate else "bitrate?"
        ext = fmt.get("ext") or "?"
        codec = fmt.get("acodec") or "?"
        stream_type = "audio-only" if is_audio_only_format(fmt) else "video+audio"
        height = fmt.get("height")
        height_label = f" | {height}p" if height else ""
        size = format_size(fmt.get("filesize") or fmt.get("filesize_approx"))
        label = f"id={fmt_id} | {ext} | {stream_type}{height_label} | {codec} | {bitrate_label} | {size}"
        choices.append(
            {
                "label": label,
                "selector": fmt_id,
                "format_id": fmt_id,
                "profile_options": deepcopy(profile_options or {}),
                "audio_only": is_audio_only_format(fmt),
            }
        )
    return choices


def youtube_metadata_profiles() -> list[dict]:
    return [
        {"extractor_args": {"youtube": {"player_client": ["web_creator", "tv", "web"]}}},
        {"extractor_args": {"youtube": {"player_client": ["mweb", "web"]}}},
        {"_no_cookies": True, "extractor_args": {"youtube": {"player_client": ["android"]}}},
        {"_no_cookies": True, "extractor_args": {"youtube": {"player_client": ["ios"]}}},
        {},
        {"_no_cookies": True},
    ]


def public_profile_options(profile_options: dict | None) -> dict:
    public_options = deepcopy(profile_options or {})
    public_options.pop("_no_cookies", None)
    return public_options


def profile_uses_cookies(profile_options: dict | None) -> bool:
    return not (profile_options or {}).get("_no_cookies", False)


def profile_label(profile_options: dict | None) -> str:
    youtube_args = (profile_options or {}).get("extractor_args", {}).get("youtube", {})
    clients = youtube_args.get("player_client") or ["default"]
    cookies_note = "без cookies" if not profile_uses_cookies(profile_options) else "с cookies"
    return f"{'+'.join(clients)} ({cookies_note})"


def describe_audio_format(fmt: dict) -> str:
    bitrate = audio_bitrate(fmt)
    ext = fmt.get("ext") or "?"
    codec = fmt.get("acodec") or "?"
    if bitrate:
        return f"id={fmt.get('format_id')} | {ext} | {codec} | ~{bitrate:g} kbps"
    return f"id={fmt.get('format_id')} | {ext} | {codec}"


def build_metadata_options(
    cookies_path: Path | None = None,
    profile_options: dict | None = None,
    logger: MiniYdlLogger | None = None,
) -> dict:
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "ignore_no_formats_error": True,
        "socket_timeout": 30,
        "remote_components": ["ejs:github"],
    }
    js_runtimes = detect_js_runtimes()
    if js_runtimes:
        options["js_runtimes"] = js_runtimes
    options.update(public_profile_options(profile_options))
    if cookies_path is not None and profile_uses_cookies(profile_options):
        options["cookiefile"] = str(cookies_path)
    if logger is not None:
        options["logger"] = logger
    return options


def resolve_audio_format(
    url: str,
    quality: str = "best",
    cookies_path: Path | None = None,
    status_callback=None,
) -> ResolvedAudioFormat | None:
    last_error: Exception | None = None
    for profile in youtube_metadata_profiles():
        if status_callback is not None:
            status_callback(f"Получаю аудиоформаты: {profile_label(profile)}")
        try:
            with yt_dlp.YoutubeDL(build_metadata_options(cookies_path, profile)) as ydl:
                info = ydl.extract_info(url, download=False)
            selected = select_audio_format((info or {}).get("formats") or [], quality)
            if selected is not None:
                return ResolvedAudioFormat(
                    format_id=str(selected["format_id"]),
                    profile_options=deepcopy(profile),
                    label=describe_audio_format(selected),
                )
        except Exception as exc:
            last_error = exc
            continue

    if last_error is not None:
        raise RuntimeError(
            "В списке форматов не нашлось доступного аудиоформата. "
            f"Последняя ошибка yt-dlp: {last_error}"
        ) from last_error
    return None


def fetch_audio_format_choices(
    url: str,
    cookies_path: Path | None = None,
    status_callback=None,
) -> list[dict]:
    last_error: Exception | None = None
    diag_lines: list[str] = []
    if status_callback is not None:
        if cookies_path is not None:
            status_callback(f"Найден cookies.txt: {cookies_path}")
        else:
            status_callback("cookies.txt рядом с приложением не найден")
        js_runtimes = detect_js_runtimes()
        if js_runtimes:
            status_callback(f"JS runtime: {', '.join(js_runtimes)}")
        else:
            status_callback("JS runtime не найден: YouTube может не отдать аудиоформаты")
    for profile in youtube_metadata_profiles():
        if status_callback is not None:
            status_callback(f"Получаю аудиоформаты: {profile_label(profile)}")
        try:
            logger = MiniYdlLogger()
            with yt_dlp.YoutubeDL(build_metadata_options(cookies_path, profile, logger)) as ydl:
                info = ydl.extract_info(url, download=False)
            formats = (info or {}).get("formats") or []
            choices = build_audio_format_choices(formats, profile)
            diag_lines.append(
                f"{profile_label(profile)}: formats={len(formats)}, "
                f"with_audio={sum(1 for fmt in formats if has_audio_format(fmt))}, "
                f"audio_only={sum(1 for fmt in formats if is_audio_only_format(fmt))}"
            )
            if logger.messages:
                diag_lines.extend(f"  {message}" for message in logger.messages[-3:])
            if choices:
                return choices
        except Exception as exc:
            last_error = exc
            diag_lines.append(f"{profile_label(profile)}: ERROR {str(exc)[:250]}")
            continue

    if last_error is not None:
        raise RuntimeError(
            "Не удалось получить список аудиоформатов. "
            f"Последняя ошибка yt-dlp: {last_error}\n\nДиагностика:\n" + "\n".join(diag_lines[-18:])
        ) from last_error
    if diag_lines:
        raise RuntimeError("Форматы с аудио не найдены.\n\nДиагностика:\n" + "\n".join(diag_lines[-18:]))
    return []


def build_ydl_options(
    output_dir: Path,
    progress_hook=None,
    cookies_path: Path | None = None,
    format_selector: str = "bestaudio/best",
    profile_options: dict | None = None,
) -> dict:
    options = {
        "format": format_selector,
        "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
        "noplaylist": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
        "quiet": True,
        "no_warnings": False,
        "remote_components": ["ejs:github"],
    }
    js_runtimes = detect_js_runtimes()
    if js_runtimes:
        options["js_runtimes"] = js_runtimes
    options.update(public_profile_options(profile_options))
    if progress_hook is not None:
        options["progress_hooks"] = [progress_hook]
    if cookies_path is not None and profile_uses_cookies(profile_options):
        options["cookiefile"] = str(cookies_path)
    return options


class AudioDownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Audio Downloader Mini")
        self.root.geometry("620x300")
        self.root.minsize(560, 280)

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=str(DEFAULT_OUTPUT_DIR))
        self.format_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Готово к скачиванию.")
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.format_choices: list[dict] = []
        self.formats_url = ""
        self.format_fetch_after_id: str | None = None
        self.format_fetch_generation = 0
        self.entry_menu = tk.Menu(self.root, tearoff=False)
        self.entry_menu.add_command(label="Вставить", command=self._paste_into_focused_entry)

        self._build_ui()
        self.url_var.trace_add("write", self._schedule_format_fetch)
        self.root.after(100, self._poll_events)

    def _build_ui(self) -> None:
        self.root.columnconfigure(1, weight=1)

        ttk.Label(self.root, text="Ссылка на видео").grid(row=0, column=0, padx=12, pady=(16, 8), sticky="w")
        self.url_entry = ttk.Entry(self.root, textvariable=self.url_var)
        self.url_entry.grid(row=0, column=1, columnspan=2, padx=(0, 12), pady=(16, 8), sticky="ew")

        ttk.Label(self.root, text="Папка сохранения").grid(row=1, column=0, padx=12, pady=8, sticky="w")
        self.output_entry = ttk.Entry(self.root, textvariable=self.output_var)
        self.output_entry.grid(row=1, column=1, padx=(0, 8), pady=8, sticky="ew")
        ttk.Button(self.root, text="Выбрать...", command=self._choose_output_dir).grid(row=1, column=2, padx=(0, 12), pady=8)

        ttk.Label(self.root, text="Доступный формат с аудио").grid(row=2, column=0, padx=12, pady=8, sticky="w")
        self.format_combo = ttk.Combobox(
            self.root,
            textvariable=self.format_var,
            values=[],
            state="disabled",
        )
        self.format_combo.grid(row=2, column=1, columnspan=2, padx=(0, 12), pady=8, sticky="ew")

        self.download_button = ttk.Button(self.root, text="Скачать выбранный формат", command=self._start_download, state="disabled")
        self.download_button.grid(row=3, column=0, columnspan=3, padx=12, pady=(14, 8), sticky="ew")

        ttk.Label(self.root, textvariable=self.status_var, wraplength=580).grid(row=4, column=0, columnspan=3, padx=12, pady=8, sticky="w")

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100)
        self.progress.grid(row=5, column=0, columnspan=3, padx=12, pady=(4, 12), sticky="ew")

        for entry in (self.url_entry, self.output_entry):
            entry.bind("<Control-KeyPress>", self._handle_paste_shortcut)
            entry.bind("<Button-3>", self._show_entry_menu)

    def _choose_output_dir(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output_var.get() or str(DEFAULT_OUTPUT_DIR))
        if selected:
            self.output_var.set(selected)

    def _handle_paste_shortcut(self, event) -> str | None:
        if is_paste_shortcut(event.keysym, event.keycode, event.state):
            event.widget.event_generate("<<Paste>>")
            return "break"
        return None

    def _paste_into_focused_entry(self) -> None:
        focused = self.root.focus_get()
        if focused is not None:
            focused.event_generate("<<Paste>>")

    def _show_entry_menu(self, event) -> str:
        event.widget.focus_set()
        self.entry_menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def _clear_format_choices(self) -> None:
        self.format_choices = []
        self.formats_url = ""
        self.format_var.set("")
        self.format_combo.config(values=[], state="disabled")
        self.download_button.config(state="disabled")

    def _schedule_format_fetch(self, *_args) -> None:
        if self.format_fetch_after_id is not None:
            self.root.after_cancel(self.format_fetch_after_id)
            self.format_fetch_after_id = None
        url = self.url_var.get().strip()
        if not is_valid_url(url):
            self._clear_format_choices()
            return
        self.format_fetch_after_id = self.root.after(700, self._start_format_fetch)

    def _start_format_fetch(self) -> None:
        self.format_fetch_after_id = None
        url = self.url_var.get().strip()
        if not is_valid_url(url):
            self._clear_format_choices()
            return
        if url == self.formats_url and self.format_choices:
            return

        self.format_fetch_generation += 1
        generation = self.format_fetch_generation
        self._clear_format_choices()
        self.status_var.set("Получаю реальные аудиоформаты...")
        threading.Thread(target=self._format_fetch_worker, args=(url, generation), daemon=True).start()

    def _format_fetch_worker(self, url: str, generation: int) -> None:
        try:
            cookies_path = find_local_cookies_file()
            choices = fetch_audio_format_choices(
                url,
                cookies_path=cookies_path,
                status_callback=lambda message: self.events.put(("status", message)),
            )
            self.events.put(("formats", {"url": url, "generation": generation, "choices": choices}))
        except Exception as exc:
            self.events.put(
                (
                    "format_error",
                    {
                        "url": url,
                        "generation": generation,
                        "message": user_facing_error(str(exc)),
                    },
                )
            )

    def _start_download(self) -> None:
        url = self.url_var.get().strip()
        output_dir = Path(self.output_var.get().strip() or DEFAULT_OUTPUT_DIR)

        if not is_valid_url(url):
            messagebox.showerror("Ошибка", "Введите ссылку, начинающуюся с http:// или https://")
            return

        selected_label = self.format_var.get()
        selected_choice = next((choice for choice in self.format_choices if choice["label"] == selected_label), None)
        if self.formats_url != url or selected_choice is None:
            self._start_format_fetch()
            messagebox.showerror("Ошибка", "Сначала дождитесь списка доступных аудиоформатов и выберите один из них.")
            return

        self.download_button.config(state="disabled")
        self.progress.config(value=0)
        self.status_var.set("Скачивание...")
        threading.Thread(target=self._download_worker, args=(url, output_dir, selected_choice), daemon=True).start()

    def _download_worker(self, url: str, output_dir: Path, selected_choice: dict) -> None:
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            cookies_path = find_local_cookies_file()

            def progress_hook(data: dict) -> None:
                if data.get("status") == "downloading":
                    total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                    downloaded = data.get("downloaded_bytes") or 0
                    if total:
                        percent = downloaded * 100.0 / total
                        self.events.put(("progress", f"{percent:.1f}"))
                elif data.get("status") == "finished":
                    self.events.put(("status", "Файл скачан, завершаю..."))

            self.events.put(("status", f"Скачиваю исходный формат: {selected_choice['label']}"))
            with yt_dlp.YoutubeDL(
                build_ydl_options(
                    output_dir,
                    progress_hook,
                    cookies_path=cookies_path,
                    format_selector=selected_choice["selector"],
                    profile_options=selected_choice["profile_options"],
                )
            ) as ydl:
                ydl.download([url])
            self.events.put(("done", f"Готово. Файл сохранён в: {output_dir}"))
        except Exception as exc:
            self.events.put(("error", user_facing_error(str(exc))))

    def _poll_events(self) -> None:
        try:
            while True:
                event, value = self.events.get_nowait()
                if event == "progress":
                    self.progress.config(value=float(value))
                    self.status_var.set(f"Скачивание: {value}%")
                elif event == "status":
                    self.status_var.set(value)
                elif event == "done":
                    self.progress.config(value=100)
                    self.status_var.set(value)
                    self.download_button.config(state="normal")
                elif event == "error":
                    self.status_var.set("Ошибка скачивания.")
                    self.download_button.config(state="normal")
                    messagebox.showerror("Ошибка скачивания", value)
                elif event == "formats":
                    data = value
                    if not isinstance(data, dict):
                        continue
                    if data.get("generation") != self.format_fetch_generation:
                        continue
                    if data.get("url") != self.url_var.get().strip():
                        continue
                    choices = data.get("choices") or []
                    if choices:
                        labels = [choice["label"] for choice in choices]
                        self.format_choices = choices
                        self.formats_url = str(data["url"])
                        self.format_combo.config(values=labels, state="readonly")
                        self.format_var.set(labels[0])
                        self.download_button.config(state="normal")
                        audio_only_count = sum(1 for choice in choices if choice.get("audio_only"))
                        if audio_only_count:
                            self.status_var.set(
                                f"Найдено форматов с аудио: {len(labels)}, audio-only: {audio_only_count}. "
                                "Выберите нужный и скачивайте."
                            )
                        else:
                            self.status_var.set(
                                f"Найдено форматов с аудио: {len(labels)}, но все они video+audio. "
                                "Для чистого audio-only обычно нужен свежий cookies.txt."
                            )
                    else:
                        self._clear_format_choices()
                        self.status_var.set(
                            "Форматы с аудио не найдены. Проверьте cookies.txt или попробуйте другое видео."
                        )
                elif event == "format_error":
                    data = value
                    if not isinstance(data, dict):
                        continue
                    if data.get("generation") != self.format_fetch_generation:
                        continue
                    if data.get("url") != self.url_var.get().strip():
                        continue
                    self._clear_format_choices()
                    self.status_var.set(str(data.get("message") or "Не удалось получить аудиоформаты."))
        finally:
            self.root.after(100, self._poll_events)


def main() -> None:
    root = tk.Tk()
    AudioDownloaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
