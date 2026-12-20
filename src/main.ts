import { invoke } from "@tauri-apps/api/core";
import { getVersion } from "@tauri-apps/api/app";
import { listen } from "@tauri-apps/api/event";
import { open } from "@tauri-apps/plugin-dialog";
import { createIcons, CircleHelp, ExternalLink, FolderOpen, Link, Search, Download, X, Settings2 } from "lucide";
import "./styles.css";

type MediaKind = "video" | "audio";

interface FormatOption {
  id: string;
  label: string;
  selector: string;
  kind: MediaKind;
}

interface VideoInfo {
  title: string;
  thumbnail: string | null;
  duration: number | null;
  formats: FormatOption[];
  isPlaylist: boolean;
  entries: PlaylistEntry[];
}

interface PlaylistEntry {
  index: number;
  id: string;
  title: string;
  thumbnail: string | null;
  duration: number | null;
}

interface ProgressPayload {
  percent: number;
  speed: string;
  eta: string;
  currentItem: number;
  totalItems: number;
}

const app = document.querySelector<HTMLElement>("#app")!;

app.innerHTML = `
  <header class="topbar">
    <div class="brand-mark">VD</div>
    <div>
      <h1>Video Downloader</h1>
      <p id="statusText">Готов к работе</p>
    </div>
    <button id="helpButton" class="icon-button topbar-action" title="Инструкция" aria-label="Открыть инструкцию">
      <i data-lucide="circle-help"></i>
    </button>
  </header>

  <section class="workspace">
    <label class="field-label" for="urlInput">Ссылка на видео или плейлист</label>
    <div class="input-action">
      <div class="input-shell">
        <i data-lucide="link"></i>
        <input id="urlInput" type="url" placeholder="Ссылка на видео или плейлист YouTube, VK, VK Video" autocomplete="off" />
      </div>
      <button id="analyzeButton" class="button primary"><i data-lucide="search"></i><span>Получить форматы</span></button>
    </div>

    <div id="mediaSummary" class="media-summary hidden">
      <img id="thumbnail" alt="" />
      <div>
        <h2 id="videoTitle"></h2>
        <p id="videoMeta"></p>
      </div>
    </div>

    <section id="playlistPanel" class="playlist-panel hidden">
      <header>
        <div>
          <span class="field-label">Ролики плейлиста</span>
          <p id="playlistSelection"></p>
        </div>
        <div class="playlist-actions">
          <button id="selectAllButton" class="button secondary small-button">Выбрать все</button>
          <button id="clearSelectionButton" class="button secondary small-button">Снять выбор</button>
        </div>
      </header>
      <div id="playlistEntries" class="playlist-entries"></div>
    </section>

    <div class="control-grid">
      <div>
        <span class="field-label">Что скачать</span>
        <div class="segmented" role="group" aria-label="Тип загрузки">
          <button class="segment active" data-kind="video">Видео</button>
          <button class="segment" data-kind="audio">Только аудио</button>
        </div>
      </div>
      <label>
        <span class="field-label">Доступный формат</span>
        <select id="formatSelect" disabled><option>Сначала получите форматы</option></select>
      </label>
    </div>

    <label class="field-label" for="outputInput">Папка сохранения</label>
    <div class="input-action folder-row">
      <div class="input-shell"><i data-lucide="folder-open"></i><input id="outputInput" type="text" /></div>
      <button id="folderButton" class="icon-button" title="Выбрать папку" aria-label="Выбрать папку"><i data-lucide="folder-open"></i></button>
    </div>

    <details class="settings" open>
      <summary><i data-lucide="settings-2"></i><span>Авторизация и сеть</span></summary>
      <div class="settings-grid">
        <label>
          <span class="field-label">Авторизация сайта</span>
          <select id="authSelect">
            <option value="none">Без авторизации</option>
            <option value="browser:chrome">Cookies из Chrome</option>
            <option value="browser:edge">Cookies из Edge</option>
            <option value="browser:firefox">Cookies из Firefox</option>
            <option value="file">Файл cookies.txt</option>
          </select>
        </label>
        <label id="cookiesField" class="hidden">
          <span class="field-label">Файл cookies.txt</span>
          <div class="input-action compact">
            <input id="cookiesInput" type="text" placeholder="Путь к cookies.txt" />
            <button id="cookiesButton" class="icon-button" title="Выбрать cookies.txt" aria-label="Выбрать cookies.txt"><i data-lucide="folder-open"></i></button>
          </div>
        </label>
        <label>
          <span class="field-label">Proxy</span>
          <input id="proxyInput" type="text" placeholder="Не используется" />
        </label>
      </div>
    </details>

    <div class="runtime-update">
      <span id="appVersion" role="status">Video Downloader</span>
      <button id="appUpdateButton" class="button secondary">Проверить обновления приложения</button>
    </div>
    <div class="runtime-update">
      <span id="ytdlpVersion" role="status" aria-live="polite">Проверяю версию yt-dlp…</span>
      <button id="updateYtdlpButton" class="button secondary">Обновить yt-dlp</button>
    </div>

    <div id="progressPanel" class="progress-panel hidden">
      <div class="progress-copy"><span id="progressLabel">Скачивание</span><strong id="progressPercent">0%</strong></div>
      <div class="progress-track"><div id="progressBar"></div></div>
      <p id="progressMeta"></p>
    </div>

    <div id="message" class="message hidden"></div>

    <footer class="actions">
      <button id="cancelButton" class="button secondary" disabled><i data-lucide="x"></i><span>Отменить</span></button>
      <button id="downloadButton" class="button primary" disabled><i data-lucide="download"></i><span>Скачать</span></button>
    </footer>
  </section>

  <dialog id="updateDialog" class="help-dialog" aria-labelledby="updateTitle">
    <form method="dialog" class="dialog-content">
      <h3 id="updateTitle"></h3>
      <p>После загрузки и проверки подписи приложение закроется для установки.</p>
      <div class="actions">
        <button class="button secondary" value="later">Позже</button>
        <button class="button primary" value="install">Установить</button>
      </div>
    </form>
  </dialog>
  <dialog id="helpDialog" class="help-dialog">
    <header class="dialog-header">
      <h2>Как пользоваться</h2>
      <button id="closeHelpButton" class="icon-button" title="Закрыть" aria-label="Закрыть инструкцию">
        <i data-lucide="x"></i>
      </button>
    </header>
    <div class="dialog-content">
      <section>
        <h3>Скачивание</h3>
        <ol>
          <li>Вставьте ссылку на видео или плейлист YouTube, VK или VK Video.</li>
          <li>Нажмите «Получить форматы».</li>
          <li>Для плейлиста отметьте нужные ролики.</li>
          <li>Выберите видео или аудио, формат и папку сохранения.</li>
          <li>Нажмите «Скачать».</li>
        </ol>
      </section>
      <section>
        <h3>Если сайт требует вход</h3>
        <ol>
          <li>Войдите в нужный сайт через Chrome или Edge.</li>
          <li>Установите расширение Get cookies.txt LOCALLY.</li>
          <li>На странице сайта выберите формат Netscape и нажмите обычный Export.</li>
          <li>В приложении выберите «Файл cookies.txt» и укажите полученный файл.</li>
          <li>Повторно нажмите «Получить форматы».</li>
        </ol>
        <button id="openExtensionButton" class="button secondary help-link">
          <i data-lucide="external-link"></i><span>Открыть страницу расширения</span>
        </button>
        <p class="dialog-note">Храните YouTube и VK cookies отдельными файлами. Не используйте Export All Cookies: он выгружает cookies остальных сайтов браузера.</p>
      </section>
    </div>
  </dialog>
`;

createIcons({ icons: { CircleHelp, ExternalLink, FolderOpen, Link, Search, Download, X, Settings2 } });

const byId = <T extends HTMLElement>(id: string) => document.querySelector<T>(`#${id}`)!;
const urlInput = byId<HTMLInputElement>("urlInput");
const outputInput = byId<HTMLInputElement>("outputInput");
const formatSelect = byId<HTMLSelectElement>("formatSelect");
const authSelect = byId<HTMLSelectElement>("authSelect");
const cookiesInput = byId<HTMLInputElement>("cookiesInput");
const proxyInput = byId<HTMLInputElement>("proxyInput");
const analyzeButton = byId<HTMLButtonElement>("analyzeButton");
const downloadButton = byId<HTMLButtonElement>("downloadButton");
const cancelButton = byId<HTMLButtonElement>("cancelButton");

let mediaKind: MediaKind = "video";
let formats: FormatOption[] = [];
let playlistEntries: PlaylistEntry[] = [];
let isPlaylist = false;
let busy = false;

outputInput.value = localStorage.getItem("outputDir") || "";
cookiesInput.value = localStorage.getItem("cookiesPath") || "";
proxyInput.value = localStorage.getItem("proxy") || "";
authSelect.value = localStorage.getItem("authMode") || "none";

function authPayload() {
  const [mode, browser = ""] = authSelect.value.split(":");
  return {
    authMode: mode,
    browser,
    cookiesPath: cookiesInput.value.trim(),
    proxy: proxyInput.value.trim(),
  };
}

function setMessage(text = "", type: "error" | "success" = "error") {
  const element = byId("message");
  element.textContent = text;
  element.className = text ? `message ${type}` : "message hidden";
}

function setBusy(value: boolean, status: string) {
  busy = value;
  byId("statusText").textContent = status;
  analyzeButton.disabled = value;
  appUpdateButton.disabled = value;
  byId<HTMLButtonElement>("updateYtdlpButton").disabled = value;
  cancelButton.disabled = !value;
  byId<HTMLButtonElement>("selectAllButton").disabled = value;
  byId<HTMLButtonElement>("clearSelectionButton").disabled = value;
  document.querySelectorAll<HTMLInputElement>(".playlist-item input").forEach((input) => {
    input.disabled = value;
  });
  updateDownloadState();
}

function selectedPlaylistItems() {
  return Array.from(document.querySelectorAll<HTMLInputElement>(".playlist-item input:checked"))
    .map((input) => Number(input.value));
}

function updateDownloadState() {
  const hasSelection = !isPlaylist || selectedPlaylistItems().length > 0;
  downloadButton.disabled = busy || !hasSelection || !formatSelect.value || !outputInput.value.trim();
}

function updatePlaylistSelection() {
  const selected = selectedPlaylistItems().length;
  byId("playlistSelection").textContent = `Выбрано ${selected} из ${playlistEntries.length}`;
  updateDownloadState();
}

function renderPlaylistEntries() {
  const container = byId("playlistEntries");
  container.replaceChildren();
  playlistEntries.forEach((entry) => {
    const row = document.createElement("label");
    row.className = "playlist-item";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = String(entry.index);
    checkbox.checked = true;
    checkbox.addEventListener("change", updatePlaylistSelection);

    const position = document.createElement("span");
    position.className = "playlist-position";
    position.textContent = String(entry.index);

    const copy = document.createElement("span");
    copy.className = "playlist-copy";
    const title = document.createElement("strong");
    title.textContent = entry.title;
    const meta = document.createElement("small");
    meta.textContent = formatDuration(entry.duration) || entry.id;
    copy.append(title, meta);

    row.append(checkbox, position, copy);
    container.append(row);
  });
  byId("playlistPanel").classList.toggle("hidden", !isPlaylist);
  updatePlaylistSelection();
}

function renderFormats() {
  const visible = formats.filter((item) => item.kind === mediaKind);
  formatSelect.replaceChildren();
  if (!visible.length) {
    formatSelect.append(new Option("Для этого режима форматы не найдены", ""));
    formatSelect.disabled = true;
  } else {
    visible.forEach((item) => formatSelect.append(new Option(item.label, item.selector)));
    formatSelect.disabled = false;
  }
  updateDownloadState();
}

function formatDuration(seconds: number | null) {
  if (!seconds) return "";
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

async function analyze() {
  if (busy) return;
  const url = urlInput.value.trim();
  if (!/^https?:\/\//i.test(url)) {
    setMessage("Введите корректную ссылку на видео.");
    return;
  }
  setMessage();
  formats = [];
  playlistEntries = [];
  isPlaylist = false;
  byId("mediaSummary").classList.add("hidden");
  byId("playlistPanel").classList.add("hidden");
  renderFormats();
  setBusy(true, "Получаю данные...");
  try {
    const info = await invoke<VideoInfo>("analyze_video", { request: { url, ...authPayload() } });
    formats = info.formats;
    playlistEntries = info.entries;
    isPlaylist = info.isPlaylist;
    byId("videoTitle").textContent = info.title;
    byId("videoMeta").textContent = isPlaylist
      ? `${playlistEntries.length} роликов · ${formats.length} вариантов качества`
      : `${formatDuration(info.duration)} · ${formats.length} форматов`;
    const thumbnail = byId<HTMLImageElement>("thumbnail");
    if (info.thumbnail) {
      thumbnail.src = info.thumbnail;
    } else {
      thumbnail.removeAttribute("src");
    }
    byId("mediaSummary").classList.remove("hidden");
    renderPlaylistEntries();
    renderFormats();
    setBusy(false, isPlaylist ? "Плейлист получен" : "Форматы получены");
  } catch (error) {
    setMessage(String(error));
    setBusy(false, "Не удалось получить форматы");
  }
}

async function download() {
  if (busy) return;
  const selected = formats.find((item) => item.selector === formatSelect.value && item.kind === mediaKind);
  if (!selected) return;
  localStorage.setItem("outputDir", outputInput.value.trim());
  localStorage.setItem("cookiesPath", cookiesInput.value.trim());
  localStorage.setItem("proxy", proxyInput.value.trim());
  localStorage.setItem("authMode", authSelect.value);
  setMessage();
  byId("progressPanel").classList.remove("hidden");
  byId("progressBar").style.width = "0%";
  byId("progressPercent").textContent = "0%";
  setBusy(true, "Скачивание...");
  try {
    const playlistItems = isPlaylist ? selectedPlaylistItems() : [];
    await invoke("download_media", {
      request: {
        url: urlInput.value.trim(),
        selector: selected.selector,
        outputDir: outputInput.value.trim(),
        isPlaylist,
        playlistItems,
        ...authPayload(),
      },
    });
    setMessage(isPlaylist ? "Выбранные ролики успешно сохранены." : "Файл успешно сохранён.", "success");
    setBusy(false, "Готово");
  } catch (error) {
    setMessage(String(error));
    setBusy(false, "Скачивание завершилось с ошибкой");
  }
}

document.querySelectorAll<HTMLButtonElement>(".segment").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".segment").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    mediaKind = button.dataset.kind as MediaKind;
    renderFormats();
  });
});

authSelect.addEventListener("change", () => {
  byId("cookiesField").classList.toggle("hidden", authSelect.value !== "file");
});
authSelect.dispatchEvent(new Event("change"));

byId("folderButton").addEventListener("click", async () => {
  const selected = await open({ directory: true, multiple: false, title: "Выберите папку сохранения" });
  if (typeof selected === "string") outputInput.value = selected;
  updateDownloadState();
});

byId("cookiesButton").addEventListener("click", async () => {
  const selected = await open({ multiple: false, filters: [{ name: "Cookies", extensions: ["txt"] }] });
  if (typeof selected === "string") cookiesInput.value = selected;
});

byId("selectAllButton").addEventListener("click", () => {
  document.querySelectorAll<HTMLInputElement>(".playlist-item input").forEach((input) => {
    input.checked = true;
  });
  updatePlaylistSelection();
});
byId("clearSelectionButton").addEventListener("click", () => {
  document.querySelectorAll<HTMLInputElement>(".playlist-item input").forEach((input) => {
    input.checked = false;
  });
  updatePlaylistSelection();
});

outputInput.addEventListener("input", updateDownloadState);
formatSelect.addEventListener("change", updateDownloadState);
analyzeButton.addEventListener("click", analyze);
urlInput.addEventListener("keydown", (event) => { if (event.key === "Enter") analyze(); });
downloadButton.addEventListener("click", download);
cancelButton.addEventListener("click", async () => { await invoke("cancel_download"); });

async function refreshYtdlpVersion() {
  try {
    const version = await invoke<string>("get_ytdlp_version");
    byId("ytdlpVersion").textContent = `yt-dlp ${version}`;
  } catch (error) {
    byId("ytdlpVersion").textContent = `Версия yt-dlp недоступна: ${String(error)}`;
  }
}

byId("updateYtdlpButton").addEventListener("click", async () => {
  if (busy) return;
  setMessage();
  setBusy(true, "Проверяю обновление yt-dlp…");
  cancelButton.disabled = true;
  byId("ytdlpVersion").textContent = "Проверка и загрузка обновления…";
  try {
    const result = await invoke<string>("update_ytdlp", { proxy: proxyInput.value.trim() });
    setMessage(result, "success");
  } catch (error) {
    setMessage(String(error));
  } finally {
    await refreshYtdlpVersion();
    setBusy(false, "Готов к работе");
  }
});

const appUpdateButton = byId<HTMLButtonElement>("appUpdateButton");
const updateDialog = byId<HTMLDialogElement>("updateDialog");
const appStatus = byId("appVersion");
let appVersion = "Video Downloader";
let availableVersion = "";

async function checkApplication(installVersion: string | null = null) {
  if (busy) return;
  setBusy(true, installVersion ? "Загрузка обновления…" : "Проверка обновлений…");
  cancelButton.disabled = true;
  appStatus.textContent = installVersion ? "Загрузка и проверка подписи…" : "Проверяю обновления…";
  try {
    const version = await invoke<string | null>("app_update", { installVersion });
    if (!version) {
      appStatus.textContent = `${appVersion} · актуальная версия`;
    } else if (installVersion) {
      appStatus.textContent = "Установщик запущен";
    } else {
      availableVersion = version;
      appStatus.textContent = `${appVersion} · доступна ${version}`;
      byId("updateTitle").textContent = `Установить Video Downloader ${version}?`;
      updateDialog.returnValue = "";
      updateDialog.showModal();
    }
  } catch (error) {
    appStatus.textContent = `${appVersion} · ${String(error)}`;
  } finally {
    setBusy(false, "Готов к работе");
  }
}
appUpdateButton.addEventListener("click", () => checkApplication());
updateDialog.addEventListener("close", () => {
  if (updateDialog.returnValue === "install") void checkApplication(availableVersion);
});
void getVersion().then(version => {
  appVersion += " " + version;
  if (!busy) appStatus.textContent = appVersion;
});
void refreshYtdlpVersion();

const helpDialog = byId<HTMLDialogElement>("helpDialog");
byId("helpButton").addEventListener("click", () => helpDialog.showModal());
byId("closeHelpButton").addEventListener("click", () => helpDialog.close());
byId("openExtensionButton").addEventListener("click", async () => {
  await invoke("open_cookie_extension");
});
helpDialog.addEventListener("click", (event) => {
  if (event.target === helpDialog) helpDialog.close();
});

listen<ProgressPayload>("download-progress", ({ payload }) => {
  const percent = Math.max(0, Math.min(100, payload.percent));
  byId("progressBar").style.width = `${percent}%`;
  byId("progressPercent").textContent = `${percent.toFixed(1)}%`;
  byId("progressMeta").textContent = [payload.speed, payload.eta && `осталось ${payload.eta}`].filter(Boolean).join(" · ");
  byId("progressLabel").textContent = payload.totalItems > 1
    ? `Скачивание: ролик ${payload.currentItem} из ${payload.totalItems}`
    : "Скачивание";
});

listen<string>("download-stage", ({ payload }) => {
  byId("progressLabel").textContent = payload;
});
