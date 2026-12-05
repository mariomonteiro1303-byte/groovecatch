// GrooveCatch: popup. Mostra a aba atual, pede o download ao service worker e exibe o progresso.
const $ = (selector) => document.querySelector(selector);
const els = {
  title: $("#tab-title"), note: $("#tab-note"), format: $("#format"), download: $("#download"),
  jobs: $("#jobs"), empty: $("#empty"), clear: $("#clear"), banner: $("#banner"), status: $("#status"),
};

let tabUrl = null;
let hostStatus = { state: "unknown" };
let jobs = {};

// Espelha a validação do programa local (que continua sendo a validação oficial).
function normalizeUrl(raw) {
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:") return null;
    const host = url.hostname.toLowerCase();
    if (host === "soundcloud.com" || host === "www.soundcloud.com") return url.toString();
    const youtube = ["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"];
    let id = null;
    if (host === "youtu.be") {
      id = url.pathname.slice(1).split("/")[0];
    } else if (youtube.includes(host)) {
      if (url.pathname === "/watch") id = url.searchParams.get("v");
      else {
        const match = url.pathname.match(/^\/(?:shorts|live|embed)\/([\w-]{11})/);
        id = match ? match[1] : null;
      }
    } else {
      return null;
    }
    return id && /^[\w-]{11}$/.test(id) ? `https://www.youtube.com/watch?v=${id}` : null;
  } catch {
    return null;
  }
}

function formatBytes(bytes) {
  if (!bytes) return "";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes, i = 0;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
  return `${value.toFixed(value >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
}

function formatEta(seconds) {
  if (seconds == null) return "";
  const s = Math.max(0, Math.round(seconds));
  return s >= 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s} s`;
}

function setBanner(text, warn = false) {
  els.banner.hidden = !text;
  els.banner.textContent = text || "";
  els.banner.classList.toggle("warn", warn);
}

function renderHost() {
  const { state, info, message } = hostStatus;
  els.status.textContent = "";
  if (state === "ok" && info) {
    const missing = [];
    if (!info.yt_dlp) missing.push("yt-dlp");
    if (!info.ffmpeg) missing.push("FFmpeg");
    if (missing.length) {
      setBanner(`Falta instalar: ${missing.join(" e ")}. Veja o README e execute o instalador de novo.`);
    } else if (!info.js_runtime) {
      setBanner("Não encontrei o Deno (ou Node). Alguns vídeos do YouTube podem falhar sem ele.", true);
    } else {
      setBanner("");
    }
    els.status.textContent = `Programa local ${info.host_version}, yt-dlp ${info.yt_dlp || "ausente"}`;
  } else if (state === "missing") {
    setBanner("Programa local não encontrado. Execute install_windows.bat e depois feche e abra o Chrome.");
  } else if (state === "forbidden") {
    setBanner("O Chrome bloqueou o acesso ao programa local. Execute install_windows.bat de novo e recarregue a extensão.");
  } else if (state === "error") {
    setBanner(`${message || "Falha ao falar com o programa local."} Detalhes em %LOCALAPPDATA%\\GrooveCatch\\logs\\host.log`);
  } else {
    setBanner("");
  }
  const blocked = state === "missing" || state === "forbidden";
  els.download.disabled = !tabUrl || blocked;
}

function renderJobs() {
  const list = Object.values(jobs).sort((a, b) => b.createdAt - a.createdAt);
  els.jobs.replaceChildren();
  els.empty.hidden = list.length > 0;
  els.clear.hidden = !list.some((j) => !["queued", "running"].includes(j.status));
  for (const job of list) {
    const li = document.createElement("li");
    li.className = "job";

    const title = document.createElement("div");
    title.className = "job-title";
    title.textContent = job.title || job.url;
    title.title = job.title || job.url;

    const meta = document.createElement("div");
    meta.className = "job-meta" + (job.status === "failed" ? " bad" : "");
    const left = document.createElement("span");
    left.textContent = job.status === "done" ? `Pronto, ${formatBytes(job.size)}` : job.message || "";
    const right = document.createElement("span");
    if (job.status === "running" && job.percent != null) {
      const bits = [`${job.percent}%`];
      if (job.speed) bits.push(`${formatBytes(job.speed)}/s`);
      if (job.eta != null) bits.push(formatEta(job.eta));
      right.textContent = bits.join("  ");
    }
    meta.append(left, right);
    li.append(title);

    if (job.status === "queued" || job.status === "running") {
      const bar = document.createElement("div");
      bar.className = "bar";
      const fill = document.createElement("span");
      fill.style.width = `${job.percent || 0}%`;
      bar.append(fill);
      li.append(bar);
    }
    li.append(meta);

    const actions = document.createElement("div");
    actions.className = "job-actions";
    if (job.status === "queued" || job.status === "running") {
      actions.append(actionButton("Cancelar", () => chrome.runtime.sendMessage({ cmd: "cancel", id: job.id }), true));
    } else if (job.status === "done") {
      actions.append(actionButton("Mostrar na pasta", () => chrome.runtime.sendMessage({ cmd: "open_folder", id: job.id })));
    }
    if (actions.children.length) li.append(actions);
    els.jobs.append(li);
  }
}

function actionButton(label, onClick, quiet = false) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  if (quiet) button.className = "quiet";
  button.addEventListener("click", onClick);
  return button;
}

function render() {
  renderJobs();
  renderHost();
}

async function readTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const normalized = tab && tab.url ? normalizeUrl(tab.url) : null;
  tabUrl = normalized;
  if (normalized) {
    els.title.textContent = (tab.title || normalized).replace(/ - YouTube$/, "");
    els.note.textContent = "Pronto para baixar.";
    els.note.classList.remove("bad");
  } else {
    els.title.textContent = "Esta aba não tem um vídeo compatível";
    els.note.textContent = "Abra a página de um vídeo do YouTube ou uma faixa do SoundCloud.";
    els.note.classList.add("bad");
  }
}

els.download.addEventListener("click", async () => {
  if (!tabUrl) return;
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const title = (tab.title || tabUrl).replace(/ - YouTube$/, "");
  await chrome.storage.local.set({ format: els.format.value });
  chrome.runtime.sendMessage({ cmd: "download", url: tabUrl, format: els.format.value, title });
});

els.clear.addEventListener("click", () => chrome.runtime.sendMessage({ cmd: "clear" }));

chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "update") {
    hostStatus = msg.hostStatus;
    jobs = msg.jobs;
    render();
  }
});

(async function init() {
  const stored = await chrome.storage.local.get("format");
  if (stored.format) els.format.value = stored.format;
  await readTab();
  const state = await chrome.runtime.sendMessage({ cmd: "state" });
  hostStatus = state.hostStatus;
  jobs = state.jobs;
  render();
})();
