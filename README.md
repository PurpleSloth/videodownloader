# Video Downloader

Простое веб-приложение на `Streamlit` для скачивания видео и аудио через `yt-dlp`.

## Требования

- Python 3.14
- `ffmpeg` (рекомендуется для склейки видео+аудио и конвертации в MP3)
- `uv` (рекомендуется для управления окружением и запуском)

На 15 июля 2026 актуальная стабильная версия `yt-dlp`: `2026.07.04`.
В зависимостях используется `yt-dlp[default]`, чтобы подтянуть дополнительные
компоненты, нужные для работы с современными ограничениями YouTube.

## Установка

```bash
uv venv
uv pip install -r requirements.txt
```

## Запуск

```bash
uv run streamlit run streamlit_app.py
```

Или на Windows через скрипт:

```bat
start_video_downloader.bat
```

Для ярлыка на рабочем столе:
- создайте ярлык на `start_video_downloader.bat`;
- в свойствах ярлыка задайте иконку (`Сменить значок...`).

## Portable-сборка

Portable-вариант собирается как отдельная папка:

```bat
build_portable.bat
```

Скрипт:

- создаёт `.venv`, если его ещё нет;
- устанавливает зависимости из `requirements-build.txt`;
- скачивает `ffmpeg.exe` и `ffprobe.exe` из yt-dlp FFmpeg Builds;
- собирает приложение через PyInstaller в `dist\VideoDownloaderPortable`.

Готовый запускной файл:

```text
dist\VideoDownloaderPortable\VideoDownloader.exe
```

В portable-папку встраиваются Python-зависимости приложения, `ffmpeg` и Node.js.
Cookies, профили браузеров, `downloader_settings.json` и скачанные медиафайлы
не входят в сборку и остаются локальными/private.

Node.js используется `yt-dlp` для решения YouTube JS-челленджей и уже входит
в portable-сборку. Устанавливать его отдельно не требуется. Cookies остаются
опциональными: часть видео работает без них, но YouTube может потребовать свежий
`cookies.txt` для конкретного IP, аккаунта или ролика.

## Cookies

Cookies можно вставить в поле `Cookies text (Netscape)` и сохранить кнопкой.

Для видео используется реальный список форматов:
- вставьте URL;
- нажмите `Получить реальные форматы`;
- выберите нужный формат из списка и скачайте.

Состояние всех полей сохраняется автоматически в `downloader_settings.json`
и восстанавливается при следующем запуске приложения.

