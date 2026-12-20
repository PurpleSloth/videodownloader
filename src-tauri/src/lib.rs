use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashSet;
use std::ffi::OsStr;
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State};
use tokio::io::{AsyncBufReadExt, BufReader};
use tokio::process::Command;

struct DownloadState(Mutex<Option<u32>>);
struct OperationState(tokio::sync::Mutex<()>);

fn hidden_command(program: impl AsRef<OsStr>) -> Command {
    let mut command = Command::new(program);
    #[cfg(target_os = "windows")]
    command.creation_flags(0x0800_0000);
    command
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct CommonRequest {
    url: String,
    auth_mode: String,
    browser: String,
    cookies_path: String,
    proxy: String,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct DownloadRequest {
    url: String,
    selector: String,
    output_dir: String,
    auth_mode: String,
    browser: String,
    cookies_path: String,
    proxy: String,
    #[serde(default)]
    is_playlist: bool,
    #[serde(default)]
    playlist_items: Vec<u64>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct FormatOption {
    id: String,
    label: String,
    selector: String,
    kind: String,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct PlaylistEntry {
    index: u64,
    id: String,
    title: String,
    thumbnail: Option<String>,
    duration: Option<f64>,
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct VideoInfo {
    title: String,
    thumbnail: Option<String>,
    duration: Option<f64>,
    formats: Vec<FormatOption>,
    is_playlist: bool,
    entries: Vec<PlaylistEntry>,
}

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct ProgressPayload {
    percent: f64,
    speed: String,
    eta: String,
    current_item: u64,
    total_items: u64,
}

fn local_binary(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("vendor")
        .join("tauri-bin")
        .join(name)
}

fn binary_path(app: &AppHandle, name: &str) -> Result<PathBuf, String> {
    if name == "yt-dlp.exe" {
        let managed = managed_ytdlp(app)?;
        if managed.is_file() {
            return Ok(managed);
        }
    }
    let local = local_binary(name);
    if cfg!(debug_assertions) && local.is_file() {
        return Ok(local);
    }
    app.path()
        .resource_dir()
        .map(|dir| dir.join("bin").join(name))
        .map_err(|error| format!("Не удалось найти служебные файлы: {error}"))
}

fn managed_ytdlp(app: &AppHandle) -> Result<PathBuf, String> {
    app.path()
        .app_local_data_dir()
        .map(|dir| dir.join("runtime").join("yt-dlp.exe"))
        .map_err(|error| format!("Не удалось найти папку обновлений: {error}"))
}

async fn ytdlp_version(path: &Path) -> Result<String, String> {
    let output = hidden_command(path)
        .args(["--ignore-config", "--version"])
        .kill_on_drop(true)
        .output()
        .await
        .map_err(|error| format!("Не удалось проверить yt-dlp: {error}"))?;
    let version = String::from_utf8_lossy(&output.stdout).trim().to_string();
    if !output.status.success() || version.is_empty() {
        return Err("Проверка запуска yt-dlp не прошла.".to_string());
    }
    Ok(version)
}

#[tauri::command]
async fn get_ytdlp_version(app: AppHandle) -> Result<String, String> {
    let operations = app.state::<OperationState>();
    let _guard = operations
        .0
        .try_lock()
        .map_err(|_| "Дождитесь завершения текущей операции.")?;
    ytdlp_version(&binary_path(&app, "yt-dlp.exe")?).await
}

#[tauri::command]
async fn update_ytdlp(app: AppHandle, proxy: String) -> Result<String, String> {
    let operations = app.state::<OperationState>();
    let _guard = operations
        .0
        .try_lock()
        .map_err(|_| "Дождитесь завершения текущей операции.")?;
    let current = binary_path(&app, "yt-dlp.exe")?;
    let previous_version = ytdlp_version(&current).await?;
    let destination = managed_ytdlp(&app)?;
    let parent = destination
        .parent()
        .ok_or("Не удалось найти папку обновлений")?;
    std::fs::create_dir_all(parent)
        .map_err(|error| format!("Не удалось создать папку обновлений: {error}"))?;
    let staging = parent.join("update-staging");
    // Удаляем только остатки прерванного обновления в нашей служебной папке.
    if staging.exists() {
        std::fs::remove_dir_all(&staging)
            .map_err(|error| format!("Не удалось очистить прошлое обновление: {error}"))?;
    }
    std::fs::create_dir(&staging).map_err(|error| error.to_string())?;
    let staged = staging.join("yt-dlp.exe");
    let result = async {
        std::fs::copy(&current, &staged).map_err(|error| format!("Не удалось подготовить обновление: {error}"))?;
        let mut command = hidden_command(&staged);
        command.args(["--ignore-config", "--update-to", "stable@latest", "--socket-timeout", "30"]);
        if !proxy.trim().is_empty() {
            command.args(["--proxy", proxy.trim()]);
        }
        // Штатный updater скачивает официальный stable-релиз и проверяет его хеш.
        let output = command.kill_on_drop(true).output().await
            .map_err(|error| format!("Не удалось запустить обновление: {error}"))?;
        if !output.status.success() {
            return Err(format!("Обновление не выполнено. Рабочая версия сохранена.\n{}",
                String::from_utf8_lossy(&output.stderr).trim()));
        }
        let version = ytdlp_version(&staged).await?;
        let backup = staging.join("previous.exe");
        let had_managed = destination.is_file();
        if had_managed {
            std::fs::rename(&destination, &backup).map_err(|error| format!("Не удалось заменить yt-dlp: {error}"))?;
        }
        if let Err(error) = std::fs::rename(&staged, &destination) {
            if had_managed {
                std::fs::rename(&backup, &destination).map_err(|restore| format!("Не удалось восстановить версию: {restore}. Копия сохранена: {}", backup.display()))?;
            }
            return Err(format!("Не удалось установить обновление: {error}"));
        }
        Ok(if version == previous_version {
            format!("yt-dlp {version}: установлена актуальная версия.")
        } else {
            format!("yt-dlp обновлён: {previous_version} → {version}. Можно скачивать без перезапуска приложения.")
        })
    }.await;
    // При неудачном восстановлении сохраняем резервную копию для восстановления.
    if destination.is_file() || !staging.join("previous.exe").exists() {
        std::fs::remove_dir_all(&staging)
            .map_err(|error| format!("Не удалось очистить файлы обновления: {error}"))?;
    }
    result
}

fn append_common_args(
    command: &mut Command,
    app: &AppHandle,
    request: &CommonRequest,
) -> Result<(), String> {
    let deno = binary_path(app, "deno.exe")?;
    let ffmpeg = binary_path(app, "ffmpeg.exe")?;
    command.args([
        "--no-color",
        "--encoding",
        "utf-8",
        "--js-runtimes",
        &format!("deno:{}", deno.display()),
        "--ffmpeg-location",
        ffmpeg
            .parent()
            .unwrap_or(Path::new("."))
            .to_string_lossy()
            .as_ref(),
    ]);
    match request.auth_mode.as_str() {
        "browser" if !request.browser.is_empty() => {
            command.args(["--cookies-from-browser", &request.browser]);
        }
        "file" if !request.cookies_path.is_empty() => {
            command.args(["--cookies", &request.cookies_path]);
        }
        _ => {}
    }
    if !request.proxy.is_empty() {
        command.args(["--proxy", &request.proxy]);
    }
    Ok(())
}

fn codec_present(value: Option<&Value>) -> bool {
    value
        .and_then(Value::as_str)
        .is_some_and(|codec| codec != "none")
}

fn codec_unknown(value: Option<&Value>) -> bool {
    value.and_then(Value::as_str).is_none_or(str::is_empty)
}

fn number(value: Option<&Value>) -> f64 {
    value.and_then(Value::as_f64).unwrap_or(0.0)
}

fn format_size(value: f64) -> String {
    if value <= 0.0 {
        return "размер неизвестен".to_string();
    }
    const UNITS: [&str; 4] = ["Б", "КБ", "МБ", "ГБ"];
    let mut size = value;
    let mut unit = 0;
    while size >= 1024.0 && unit < UNITS.len() - 1 {
        size /= 1024.0;
        unit += 1;
    }
    format!("{size:.1} {}", UNITS[unit])
}

fn friendly_error(raw_error: &str) -> String {
    if raw_error.contains("Could not copy Chrome cookie database") {
        return "Браузер сейчас блокирует базу cookies. Полностью закройте его, включая фоновые процессы, и повторите попытку. Либо выберите Firefox или укажите файл cookies.txt.".to_string();
    }
    if raw_error.contains("Sign in to confirm you're not a bot") {
        return "YouTube требует авторизацию для этого видео или IP. Выберите cookies из браузера либо укажите свежий файл cookies.txt.".to_string();
    }
    if raw_error.contains("Failed to decrypt with DPAPI") || raw_error.contains("failed to decrypt")
    {
        return "Windows не разрешила расшифровать cookies выбранного браузера. Используйте Firefox или экспортированный файл cookies.txt.".to_string();
    }

    let mut seen = HashSet::new();
    raw_error
        .lines()
        .filter(|line| seen.insert(line.trim().to_string()))
        .collect::<Vec<_>>()
        .join("\n")
}

fn parse_formats(info: &Value) -> Vec<FormatOption> {
    let mut rows: Vec<&Value> = info["formats"]
        .as_array()
        .map(|items| items.iter().collect())
        .unwrap_or_default();
    rows.sort_by(|a, b| {
        let score = |item: &Value| {
            number(item.get("height")) * 1_000_000.0
                + number(item.get("fps")) * 10_000.0
                + number(item.get("tbr"))
        };
        score(b)
            .partial_cmp(&score(a))
            .unwrap_or(std::cmp::Ordering::Equal)
    });

    let mut result = Vec::new();
    let mut seen = HashSet::new();
    for item in rows {
        let id = item["format_id"].as_str().unwrap_or_default();
        if id.is_empty() {
            continue;
        }
        let height = number(item.get("height")) as u64;
        let video_ext = item["video_ext"].as_str().unwrap_or("none");
        let has_video = codec_present(item.get("vcodec")) || height > 0 || video_ext != "none";
        let has_audio = codec_present(item.get("acodec"));
        // VK Video marks progressive MP4 streams as unknown/unknown even though
        // they contain both H.264 video and AAC audio.
        let unknown_combined =
            has_video && codec_unknown(item.get("vcodec")) && codec_unknown(item.get("acodec"));
        let ext = item["ext"].as_str().unwrap_or("?");
        let size = number(item.get("filesize")).max(number(item.get("filesize_approx")));
        if has_video {
            let fps = number(item.get("fps")) as u64;
            let key = format!("v:{id}");
            if seen.insert(key) {
                let selector = if has_audio || unknown_combined {
                    id.to_string()
                } else {
                    format!("{id}+bestaudio/best")
                };
                let fps_label = if fps > 0 {
                    format!(" · {fps} fps")
                } else {
                    String::new()
                };
                result.push(FormatOption {
                    id: id.to_string(),
                    selector,
                    kind: "video".to_string(),
                    label: format!(
                        "{}p{} · {} · {}",
                        height.max(1),
                        fps_label,
                        ext.to_uppercase(),
                        format_size(size)
                    ),
                });
            }
        } else if has_audio {
            let abr = number(item.get("abr")).max(number(item.get("tbr")));
            let key = format!("a:{id}");
            if seen.insert(key) {
                result.push(FormatOption {
                    id: id.to_string(),
                    selector: id.to_string(),
                    kind: "audio".to_string(),
                    label: format!(
                        "{:.0} кбит/с · {} · {}",
                        abr,
                        ext.to_uppercase(),
                        format_size(size)
                    ),
                });
            }
        }
    }
    result
}

fn playlist_formats() -> Vec<FormatOption> {
    let mut formats = vec![FormatOption {
        id: "playlist-best".to_string(),
        label: "Лучшее доступное качество".to_string(),
        selector: "bv*+ba/b".to_string(),
        kind: "video".to_string(),
    }];
    for height in [2160, 1440, 1080, 720, 480] {
        formats.push(FormatOption {
            id: format!("playlist-{height}"),
            label: format!("До {height}p"),
            selector: format!("bv*[height<={height}]+ba/b[height<={height}]"),
            kind: "video".to_string(),
        });
    }
    formats.push(FormatOption {
        id: "playlist-audio".to_string(),
        label: "Лучшее доступное аудио".to_string(),
        selector: "ba".to_string(),
        kind: "audio".to_string(),
    });
    formats
}

fn thumbnail(value: &Value) -> Option<String> {
    value["thumbnail"].as_str().map(str::to_string).or_else(|| {
        value["thumbnails"]
            .as_array()
            .and_then(|items| items.iter().rev().find_map(|item| item["url"].as_str()))
            .map(str::to_string)
    })
}

fn parse_media_info(info: &Value) -> VideoInfo {
    let is_playlist = matches!(info["_type"].as_str(), Some("playlist" | "multi_video"));
    if !is_playlist {
        return VideoInfo {
            title: info["title"].as_str().unwrap_or("Без названия").to_string(),
            thumbnail: thumbnail(info),
            duration: info["duration"].as_f64(),
            formats: parse_formats(info),
            is_playlist: false,
            entries: Vec::new(),
        };
    }

    let entries = info["entries"]
        .as_array()
        .into_iter()
        .flatten()
        .enumerate()
        .filter_map(|(position, entry)| {
            let id = entry["id"].as_str()?.to_string();
            let index = entry["playlist_index"]
                .as_u64()
                .or_else(|| entry["playlist_autonumber"].as_u64())
                .unwrap_or(position as u64 + 1);
            Some(PlaylistEntry {
                index,
                id,
                title: entry["title"]
                    .as_str()
                    .unwrap_or("Без названия")
                    .to_string(),
                thumbnail: thumbnail(entry),
                duration: entry["duration"].as_f64(),
            })
        })
        .collect::<Vec<_>>();
    let root_thumbnail = thumbnail(info).or_else(|| {
        entries
            .iter()
            .find_map(|entry| entry.thumbnail.as_ref().cloned())
    });

    VideoInfo {
        title: info["title"].as_str().unwrap_or("Плейлист").to_string(),
        thumbnail: root_thumbnail,
        duration: None,
        formats: playlist_formats(),
        is_playlist: true,
        entries,
    }
}

fn download_scope_args(is_playlist: bool, playlist_items: &[u64]) -> Result<Vec<String>, String> {
    if !is_playlist {
        return Ok(vec!["--no-playlist".to_string()]);
    }
    if playlist_items.is_empty() {
        return Err("Выберите хотя бы один ролик из плейлиста.".to_string());
    }
    let selected = playlist_items
        .iter()
        .map(u64::to_string)
        .collect::<Vec<_>>()
        .join(",");
    Ok(vec![
        "--yes-playlist".to_string(),
        "--playlist-items".to_string(),
        selected,
        "--ignore-errors".to_string(),
    ])
}

fn overall_progress(item_percent: f64, playlist_index: Option<u64>, selected_items: &[u64]) -> f64 {
    let item_percent = item_percent.clamp(0.0, 100.0);
    if selected_items.is_empty() {
        return item_percent;
    }
    let Some(position) = playlist_index.and_then(|index| {
        selected_items
            .iter()
            .position(|selected| *selected == index)
    }) else {
        return item_percent;
    };
    ((position as f64 + item_percent / 100.0) / selected_items.len() as f64) * 100.0
}

#[tauri::command]
async fn analyze_video(app: AppHandle, request: CommonRequest) -> Result<VideoInfo, String> {
    let operations = app.state::<OperationState>();
    let _guard = operations
        .0
        .try_lock()
        .map_err(|_| "Дождитесь завершения текущей операции.")?;
    let ytdlp = binary_path(&app, "yt-dlp.exe")?;
    let mut command = hidden_command(ytdlp);
    append_common_args(&mut command, &app, &request)?;
    command.args([
        "--yes-playlist",
        "--flat-playlist",
        "--dump-single-json",
        "--skip-download",
        &request.url,
    ]);
    let output = command
        .output()
        .await
        .map_err(|error| format!("Не удалось запустить yt-dlp: {error}"))?;
    if !output.status.success() {
        let error = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(if error.is_empty() {
            "Сервис не вернул данные о видео.".to_string()
        } else {
            friendly_error(&error)
        });
    }
    let info: Value = serde_json::from_slice(&output.stdout)
        .map_err(|error| format!("Некорректный ответ yt-dlp: {error}"))?;
    let parsed = parse_media_info(&info);
    if parsed.is_playlist && parsed.entries.is_empty() {
        return Err("В плейлисте не найдено доступных роликов.".to_string());
    }
    Ok(parsed)
}

#[tauri::command]
async fn download_media(
    app: AppHandle,
    state: State<'_, DownloadState>,
    request: DownloadRequest,
) -> Result<(), String> {
    let operations = app.state::<OperationState>();
    let _guard = operations
        .0
        .try_lock()
        .map_err(|_| "Дождитесь завершения текущей операции.")?;
    let common = CommonRequest {
        url: request.url.clone(),
        auth_mode: request.auth_mode,
        browser: request.browser,
        cookies_path: request.cookies_path,
        proxy: request.proxy,
    };
    let ytdlp = binary_path(&app, "yt-dlp.exe")?;
    let mut command = hidden_command(ytdlp);
    append_common_args(&mut command, &app, &common)?;
    let scope_args = download_scope_args(request.is_playlist, &request.playlist_items)?;
    command.args(&scope_args);
    let output_template = if request.is_playlist {
        "%(playlist_title).150B/%(playlist_index)03d - %(title).180B [%(id)s].%(ext)s"
    } else {
        "%(title).200B [%(id)s].%(ext)s"
    };
    command.args([
        "--newline",
        "--windows-filenames",
        "--progress-template",
        "download:__VD_PROGRESS__%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s|%(info.playlist_index)s",
        "-f",
        &request.selector,
        "-P",
        &request.output_dir,
        "-o",
        output_template,
        &request.url,
    ]);
    command.stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = command
        .spawn()
        .map_err(|error| format!("Не удалось запустить скачивание: {error}"))?;
    *state.0.lock().map_err(|_| "Ошибка состояния загрузки")? = child.id();

    let stdout = child.stdout.take().ok_or("Не удалось прочитать прогресс")?;
    let stderr = child.stderr.take().ok_or("Не удалось прочитать журнал")?;
    let errors = tauri::async_runtime::spawn(async move {
        let mut lines = BufReader::new(stderr).lines();
        let mut collected = Vec::new();
        while let Ok(Some(line)) = lines.next_line().await {
            collected.push(line);
        }
        collected
    });

    let selected_items = request.playlist_items;
    let total_items = if request.is_playlist {
        selected_items.len() as u64
    } else {
        1
    };
    let mut lines = BufReader::new(stdout).lines();
    while let Ok(Some(line)) = lines.next_line().await {
        if let Some(progress) = line.strip_prefix("__VD_PROGRESS__") {
            let parts: Vec<&str> = progress.split('|').collect();
            let item_percent = parts
                .first()
                .unwrap_or(&"0")
                .trim()
                .trim_end_matches('%')
                .replace(',', ".")
                .parse()
                .unwrap_or(0.0);
            let playlist_index = parts
                .get(3)
                .and_then(|value| value.trim().parse::<u64>().ok());
            let current_item = playlist_index
                .and_then(|index| {
                    selected_items
                        .iter()
                        .position(|selected| *selected == index)
                })
                .map(|position| position as u64 + 1)
                .unwrap_or(1);
            let _ = app.emit(
                "download-progress",
                ProgressPayload {
                    percent: overall_progress(item_percent, playlist_index, &selected_items),
                    speed: parts.get(1).unwrap_or(&"").trim().to_string(),
                    eta: parts.get(2).unwrap_or(&"").trim().to_string(),
                    current_item,
                    total_items,
                },
            );
        } else if line.contains("Merging formats")
            || line.contains("Fixing")
            || line.contains("Deleting original")
        {
            let _ = app.emit("download-stage", "Объединение дорожек");
        }
    }

    let status = child
        .wait()
        .await
        .map_err(|error| format!("Ошибка ожидания yt-dlp: {error}"))?;
    *state.0.lock().map_err(|_| "Ошибка состояния загрузки")? = None;
    let error_lines = errors.await.unwrap_or_default();
    if status.success() {
        Ok(())
    } else {
        let message = error_lines
            .into_iter()
            .rev()
            .take(8)
            .collect::<Vec<_>>()
            .into_iter()
            .rev()
            .collect::<Vec<_>>()
            .join("\n");
        Err(if message.is_empty() {
            "Скачивание прервано.".to_string()
        } else {
            friendly_error(&message)
        })
    }
}

#[tauri::command]
async fn cancel_download(state: State<'_, DownloadState>) -> Result<(), String> {
    let pid = *state.0.lock().map_err(|_| "Ошибка состояния загрузки")?;
    if let Some(pid) = pid {
        hidden_command("taskkill")
            .args(["/PID", &pid.to_string(), "/T", "/F"])
            .output()
            .await
            .map_err(|error| format!("Не удалось отменить загрузку: {error}"))?;
    }
    Ok(())
}

#[tauri::command]
async fn open_cookie_extension() -> Result<(), String> {
    hidden_command("rundll32.exe")
        .args([
            "url.dll,FileProtocolHandler",
            "https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc",
        ])
        .spawn()
        .map(|_| ())
        .map_err(|error| format!("Не удалось открыть страницу расширения: {error}"))
}

#[tauri::command]
async fn app_update(
    app: AppHandle,
    install_version: Option<String>,
) -> Result<Option<String>, String> {
    use tauri_plugin_updater::UpdaterExt;

    let operations = app.state::<OperationState>();
    let _guard = operations
        .0
        .try_lock()
        .map_err(|_| "Дождитесь завершения текущей операции.")?;
    let updater = app
        .updater_builder()
        .timeout(std::time::Duration::from_secs(300))
        .build()
        .map_err(|error| error.to_string())?;
    let Some(update) = updater.check().await.map_err(|error| {
        format!("Не удалось проверить обновления приложения. Проверьте доступ к GitHub. {error}")
    })?
    else {
        return Ok(None);
    };
    if let Some(expected) = install_version {
        if expected != update.version {
            return Err("Версия изменилась. Проверьте обновления ещё раз.".into());
        }
        update
            .download_and_install(|_, _| {}, || {})
            .await
            .map_err(|error| format!("Не удалось установить обновление. {error}"))?;
    }
    Ok(Some(update.version))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_dialog::init())
        .manage(DownloadState(Mutex::new(None)))
        .manage(OperationState(tokio::sync::Mutex::new(())))
        .invoke_handler(tauri::generate_handler![
            analyze_video,
            download_media,
            cancel_download,
            get_ytdlp_version,
            update_ytdlp,
            app_update,
            open_cookie_extension
        ])
        .run(tauri::generate_context!())
        .expect("ошибка запуска Video Downloader");
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn parses_single_video_and_playlist_entries() {
        let video = parse_media_info(&json!({
            "title": "Один ролик",
            "duration": 42,
            "formats": [{
                "format_id": "18",
                "height": 360,
                "vcodec": "avc1",
                "acodec": "mp4a",
                "video_ext": "mp4",
                "ext": "mp4"
            }]
        }));
        assert!(!video.is_playlist);
        assert!(video.entries.is_empty());
        assert!(!video.formats.is_empty());

        let playlist = parse_media_info(&json!({
            "_type": "playlist",
            "title": "Подборка",
            "entries": [
                {"id": "one", "title": "Первый", "duration": 10, "playlist_index": 1},
                null,
                {"title": "Недоступный"},
                {"id": "four", "title": "Четвёртый", "duration": 40, "playlist_index": 4}
            ]
        }));
        assert!(playlist.is_playlist);
        assert_eq!(playlist.entries.len(), 2);
        assert_eq!(playlist.entries[0].index, 1);
        assert_eq!(playlist.entries[1].index, 4);
        assert!(playlist.formats.iter().any(|item| item.kind == "video"));
        assert!(playlist.formats.iter().any(|item| item.kind == "audio"));
    }

    #[test]
    fn download_scope_selects_only_requested_playlist_items() {
        assert_eq!(download_scope_args(false, &[]).unwrap(), ["--no-playlist"]);

        let playlist_args = download_scope_args(true, &[2, 5]).unwrap();
        assert_eq!(
            playlist_args,
            [
                "--yes-playlist",
                "--playlist-items",
                "2,5",
                "--ignore-errors"
            ]
        );
        assert!(download_scope_args(true, &[]).is_err());
    }

    #[test]
    fn playlist_progress_uses_position_among_selected_items() {
        assert_eq!(overall_progress(50.0, Some(2), &[1, 2, 3, 4, 5]), 30.0);
        assert_eq!(overall_progress(50.0, Some(5), &[2, 5]), 75.0);
        assert_eq!(overall_progress(25.0, None, &[]), 25.0);
    }
}
