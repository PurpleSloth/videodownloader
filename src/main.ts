import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { open } from "@tauri-apps/plugin-dialog";
import { createIcons, FolderOpen, Link, Search, Download, X, Settings2 } from "lucide";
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
}

interface ProgressPayload {
  percent: number;
  speed: string;
  eta: string;
}

const app = document.querySelector<HTMLElement>("#app")!;

app.innerHTML = `
  <header class="topbar">
    <div class="brand-mark">VD</div>
    <div>
      <h1>Video Downloader</h1>
      <p id="statusText">Готов к работе</p>
    </div>
  </header>

  <section class="workspace">
    <label class="field-label" for="urlInput">Ссылка на видео</label>
    <div class="input-action">
      <div class="input-shell">
        <i data-lucide="link"></i>
        <input id="urlInput" type="url" placeholder="https://www.youtube.com/watch?v=..." autocomplete="off" />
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
          <span class="field-label">Авторизация YouTube</span>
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
`;

createIcons({ icons: { FolderOpen, Link, Search, Download, X, Settings2 } });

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
  cancelButton.disabled = !value;
  updateDownloadState();
}

function updateDownloadState() {
  downloadButton.disabled = busy || !formatSelect.value || !outputInput.value.trim();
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
  const url = urlInput.value.trim();
  if (!/^https?:\/\//i.test(url)) {
    setMessage("Введите корректную ссылку на видео.");
    return;
  }
  setMessage();
  setBusy(true, "Получаю данные о видео...");
  try {
    const info = await invoke<VideoInfo>("analyze_video", { request: { url, ...authPayload() } });
    formats = info.formats;
    byId("videoTitle").textContent = info.title;
    byId("videoMeta").textContent = `${formatDuration(info.duration)} · ${formats.length} форматов`;
    const thumbnail = byId<HTMLImageElement>("thumbnail");
    if (info.thumbnail) thumbnail.src = info.thumbnail;
    byId("mediaSummary").classList.remove("hidden");
    renderFormats();
    setBusy(false, "Форматы получены");
  } catch (error) {
    setMessage(String(error));
    setBusy(false, "Не удалось получить форматы");
  }
}

async function download() {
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
    await invoke("download_media", {
      request: {
        url: urlInput.value.trim(),
        selector: selected.selector,
        outputDir: outputInput.value.trim(),
        ...authPayload(),
      },
    });
    setMessage("Файл успешно сохранён.", "success");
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

outputInput.addEventListener("input", updateDownloadState);
formatSelect.addEventListener("change", updateDownloadState);
analyzeButton.addEventListener("click", analyze);
urlInput.addEventListener("keydown", (event) => { if (event.key === "Enter") analyze(); });
downloadButton.addEventListener("click", download);
cancelButton.addEventListener("click", async () => { await invoke("cancel_download"); });

listen<ProgressPayload>("download-progress", ({ payload }) => {
  const percent = Math.max(0, Math.min(100, payload.percent));
  byId("progressBar").style.width = `${percent}%`;
  byId("progressPercent").textContent = `${percent.toFixed(1)}%`;
  byId("progressMeta").textContent = [payload.speed, payload.eta && `осталось ${payload.eta}`].filter(Boolean).join(" · ");
});

listen<string>("download-stage", ({ payload }) => {
  byId("progressLabel").textContent = payload;
});
