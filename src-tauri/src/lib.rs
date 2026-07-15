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
struct VideoInfo {
    title: String,
    thumbnail: Option<String>,
    duration: Option<f64>,
    formats: Vec<FormatOption>,
}

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct ProgressPayload {
    percent: f64,
    speed: String,
    eta: String,
}

fn local_binary(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("..")
        .join("vendor")
        .join("tauri-bin")
        .join(name)
}

fn binary_path(app: &AppHandle, name: &str) -> Result<PathBuf, String> {
    let local = local_binary(name);
    if cfg!(debug_assertions) && local.is_file() {
        return Ok(local);
    }
    app.path()
        .resource_dir()
        .map(|dir| dir.join("bin").join(name))
        .map_err(|error| format!("Не удалось найти служебные файлы: {error}"))
}

fn append_common_args(command: &mut Command, app: &AppHandle, request: &CommonRequest) -> Result<(), String> {
    let deno = binary_path(app, "deno.exe")?;
    let ffmpeg = binary_path(app, "ffmpeg.exe")?;
    command.args([
        "--no-playlist",
        "--no-color",
        "--encoding",
        "utf-8",
        "--js-runtimes",
        &format!("deno:{}", deno.display()),
        "--ffmpeg-location",
        ffmpeg.parent().unwrap_or(Path::new(".")).to_string_lossy().as_ref(),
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
    value.and_then(Value::as_str).is_some_and(|codec| codec != "none")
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
    if raw_error.contains("Failed to decrypt with DPAPI")
        || raw_error.contains("failed to decrypt")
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
    let mut rows: Vec<&Value> = info["formats"].as_array().map(|items| items.iter().collect()).unwrap_or_default();
    rows.sort_by(|a, b| {
        let score = |item: &Value| {
            number(item.get("height")) * 1_000_000.0
                + number(item.get("fps")) * 10_000.0
                + number(item.get("tbr"))
        };
        score(b).partial_cmp(&score(a)).unwrap_or(std::cmp::Ordering::Equal)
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
        let unknown_combined = has_video
            && codec_unknown(item.get("vcodec"))
            && codec_unknown(item.get("acodec"));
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
                    label: format!("{:.0} кбит/с · {} · {}", abr, ext.to_uppercase(), format_size(size)),
                });
            }
        }
    }
    result
}

#[tauri::command]
async fn analyze_video(app: AppHandle, request: CommonRequest) -> Result<VideoInfo, String> {
    let ytdlp = binary_path(&app, "yt-dlp.exe")?;
    let mut command = hidden_command(ytdlp);
    append_common_args(&mut command, &app, &request)?;
    command.args(["--dump-single-json", "--skip-download", &request.url]);
    let output = command.output().await.map_err(|error| format!("Не удалось запустить yt-dlp: {error}"))?;
    if !output.status.success() {
        let error = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(if error.is_empty() {
            "Сервис не вернул данные о видео.".to_string()
        } else {
            friendly_error(&error)
        });
    }
    let info: Value = serde_json::from_slice(&output.stdout).map_err(|error| format!("Некорректный ответ yt-dlp: {error}"))?;
    Ok(VideoInfo {
        title: info["title"].as_str().unwrap_or("Без названия").to_string(),
        thumbnail: info["thumbnail"].as_str().map(str::to_string),
        duration: info["duration"].as_f64(),
        formats: parse_formats(&info),
    })
}

#[tauri::command]
async fn download_media(
    app: AppHandle,
    state: State<'_, DownloadState>,
    request: DownloadRequest,
) -> Result<(), String> {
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
    command.args([
        "--newline",
        "--windows-filenames",
        "--progress-template",
        "download:__VD_PROGRESS__%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
        "-f",
        &request.selector,
        "-P",
        &request.output_dir,
        "-o",
        "%(title).200B [%(id)s].%(ext)s",
        &request.url,
    ]);
    command.stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = command.spawn().map_err(|error| format!("Не удалось запустить скачивание: {error}"))?;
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

    let mut lines = BufReader::new(stdout).lines();
    while let Ok(Some(line)) = lines.next_line().await {
        if let Some(progress) = line.strip_prefix("__VD_PROGRESS__") {
            let parts: Vec<&str> = progress.split('|').collect();
            let percent = parts.first().unwrap_or(&"0").trim().trim_end_matches('%').replace(',', ".").parse().unwrap_or(0.0);
            let _ = app.emit("download-progress", ProgressPayload {
                percent,
                speed: parts.get(1).unwrap_or(&"").trim().to_string(),
                eta: parts.get(2).unwrap_or(&"").trim().to_string(),
            });
        } else if line.contains("Merging formats") || line.contains("Fixing") || line.contains("Deleting original") {
            let _ = app.emit("download-stage", "Объединение дорожек");
        }
    }

    let status = child.wait().await.map_err(|error| format!("Ошибка ожидания yt-dlp: {error}"))?;
    *state.0.lock().map_err(|_| "Ошибка состояния загрузки")? = None;
    let error_lines = errors.await.unwrap_or_default();
    if status.success() {
        Ok(())
    } else {
        let message = error_lines.into_iter().rev().take(8).collect::<Vec<_>>().into_iter().rev().collect::<Vec<_>>().join("\n");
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(DownloadState(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![
            analyze_video,
            download_media,
            cancel_download,
            open_cookie_extension
        ])
        .run(tauri::generate_context!())
        .expect("ошибка запуска Video Downloader");
}
