// GrooveCatch: service worker. Mantém a conexão com o programa local (Native Messaging)
// e guarda o estado dos downloads para o popup poder fechar e reabrir.
const HOST = "com.groovecatch.host";

let port = null;
let hostStatus = { state: "unknown", message: "" };
let jobs = {};
let saveTimer = null;

const ready = chrome.storage.session.get("jobs").then((stored) => {
  jobs = stored.jobs || {};
});

function persist() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => chrome.storage.session.set({ jobs }), 200);
}

function broadcast() {
  chrome.runtime.sendMessage({ type: "update", hostStatus, jobs }).catch(() => {});
}

function connect() {
  if (port) return port;
  try {
    port = chrome.runtime.connectNative(HOST);
  } catch (error) {
    port = null;
    hostStatus = { state: "error", message: String(error) };
    broadcast();
    return null;
  }
  port.onMessage.addListener(onHostMessage);
  port.onDisconnect.addListener(() => {
    const reason = chrome.runtime.lastError ? chrome.runtime.lastError.message : "";
    port = null;
    let state = "error";
    if (/not found/i.test(reason)) state = "missing";
    else if (/forbidden/i.test(reason)) state = "forbidden";
    hostStatus = { state, message: reason || "O programa local foi encerrado." };
    for (const job of Object.values(jobs)) {
      if (job.status === "queued" || job.status === "running") {
        job.status = "failed";
        job.message = "O programa local foi encerrado.";
      }
    }
    persist();
    broadcast();
  });
  return port;
}

function onHostMessage(msg) {
  const job = msg.id ? jobs[msg.id] : null;
  switch (msg.type) {
    case "pong":
      hostStatus = { state: "ok", info: msg };
      break;
    case "started":
      if (job) { job.status = "running"; job.message = "Iniciando"; }
      break;
    case "progress":
      if (job) {
        job.status = "running";
        job.percent = msg.percent;
        job.message = msg.message;
        job.speed = msg.speed;
        job.eta = msg.eta;
        if (msg.title) job.title = msg.title;
      }
      break;
    case "done":
      if (job) {
        Object.assign(job, { status: "done", percent: 100, message: "Pronto", path: msg.path,
                             filename: msg.filename, size: msg.size });
        if (msg.title) job.title = msg.title;
      }
      break;
    case "cancelled":
      if (job) { job.status = "cancelled"; job.message = "Cancelado"; }
      break;
    case "error":
      if (job) { job.status = "failed"; job.message = msg.message; job.code = msg.code; }
      break;
  }
  persist();
  broadcast();
}

function send(payload) {
  const p = connect();
  if (!p) return false;
  try {
    p.postMessage(payload);
    return true;
  } catch (error) {
    return false;
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  (async () => {
    await ready;
    switch (msg.cmd) {
      case "state":
        send({ cmd: "ping" });
        sendResponse({ hostStatus, jobs });
        break;
      case "download": {
        const id = crypto.randomUUID();
        jobs[id] = { id, url: msg.url, format: msg.format, title: msg.title || msg.url,
                     status: "queued", percent: 0, message: "Na fila", createdAt: Date.now() };
        if (!send({ cmd: "download", id, url: msg.url, format: msg.format })) {
          jobs[id].status = "failed";
          jobs[id].message = "Não foi possível falar com o programa local.";
        }
        persist();
        broadcast();
        sendResponse({ ok: true, id });
        break;
      }
      case "cancel":
        send({ cmd: "cancel", id: msg.id });
        sendResponse({ ok: true });
        break;
      case "open_folder":
        send({ cmd: "open_folder", path: msg.id && jobs[msg.id] ? jobs[msg.id].path : undefined });
        sendResponse({ ok: true });
        break;
      case "clear":
        for (const [id, job] of Object.entries(jobs)) {
          if (!["queued", "running"].includes(job.status)) delete jobs[id];
        }
        persist();
        broadcast();
        sendResponse({ ok: true });
        break;
      default:
        sendResponse({ ok: false });
    }
  })();
  return true;
});
