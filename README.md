# Video Downloader

Нативное Windows-приложение на Tauri для скачивания видео и аудио через
`yt-dlp`.

Приложение получает реальные форматы для указанной ссылки, поддерживает
анонимный режим, cookies из Chrome/Edge/Firefox и импорт `cookies.txt`. Получателю
готового приложения не требуется устанавливать Python, Node.js, Deno или
`ffmpeg`.

## Ветки проекта

- `codex/tauri-rewrite` — текущая нативная версия на Tauri.
- `codex/streamlit-archive` — сохранённая версия на Streamlit и PyInstaller.
- `main` — существующая основная ветка до завершения проверки Tauri-версии.

## Разработка

На компьютере разработчика необходимы:

- Node.js 22 или новее;
- Rust stable;
- WebView2, штатно присутствующий в Windows 10/11.

Первый запуск:

```powershell
npm install
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\download_tauri_dependencies.ps1
npm run tauri dev
```

Сценарий зависимостей скачивает официальные `yt-dlp.exe` и Deno. `ffmpeg`
подготавливается существующим `scripts/download_ffmpeg.ps1`.

## Сборка установщика

```bat
build_tauri.bat
```

Готовый NSIS-установщик находится в:

```text
src-tauri\target\release\bundle\nsis
```

Это один файл `Video Downloader_*_x64-setup.exe`. Он устанавливается для
текущего пользователя без прав администратора и содержит `yt-dlp`, Deno,
`ffmpeg` и загрузчик WebView2.

## Авторизация YouTube

Сначала приложение обращается к YouTube без авторизации. Если YouTube требует
подтверждение пользователя, в разделе `Авторизация и сеть` можно выбрать
cookies из Chrome/Edge/Firefox либо указать файл `cookies.txt` в формате Netscape.

Cookies и пути сохранения остаются только на компьютере пользователя и не
включаются в Git или установщик.
