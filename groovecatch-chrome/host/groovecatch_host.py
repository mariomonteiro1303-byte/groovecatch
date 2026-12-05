#!/usr/bin/env python3
"""GrooveCatch: programa local (Native Messaging host) para a extensão do Chrome.

Recebe pedidos da extensão (JSON com prefixo de 4 bytes no stdin), executa o
yt-dlp e o FFmpeg neste computador e devolve eventos de progresso (stdout).

Regras de segurança:
- nunca executa comandos recebidos; só aceita links https de plataformas da lista;
- só aceita formatos da lista FORMATS;
- grava somente na pasta de saída (padrão: Downloads/GrooveCatch);
- nada além de mensagens do protocolo pode ir para o stdout.
"""
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HOST_VERSION = "0.1.0"
APP_DIR = Path(__file__).resolve().parent
MAX_MESSAGE = 1_000_000

# Guardados antes de qualquer redirecionamento do sys.stdout.
_STDIN = sys.stdin.buffer
_STDOUT = sys.stdout.buffer
_WRITE_LOCK = threading.Lock()


def _log_dir():
    base = os.environ.get("GROOVECATCH_LOG_DIR")
    if base:
        return Path(base)
    root = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(root) / "GrooveCatch" / "logs"


def _setup_logging():
    log = logging.getLogger("groovecatch.host")
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    try:
        folder = _log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(folder / "host.log", encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        log.addHandler(handler)
    except OSError:
        log.addHandler(logging.NullHandler())
    return log


LOG = _setup_logging()


def output_dir():
    custom = os.environ.get("GROOVECATCH_OUTPUT_DIR")
    path = Path(custom) if custom else Path.home() / "Downloads" / "GrooveCatch"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


# ---------------------------------------------------------------- protocolo

def read_message():
    """Lê uma mensagem do Chrome. Retorna None quando o Chrome fecha a conexão."""
    raw = _STDIN.read(4)
    if len(raw) < 4:
        return None
    (length,) = struct.unpack("=I", raw)
    if length > MAX_MESSAGE:
        raise ValueError("Mensagem grande demais.")
    data = _STDIN.read(length)
    if len(data) < length:
        return None
    return json.loads(data.decode("utf-8"))


def send(message):
    data = json.dumps(message, ensure_ascii=False).encode("utf-8")
    if len(data) > MAX_MESSAGE:
        data = json.dumps({"type": "error", "code": "too_large",
                           "message": "Resposta grande demais."}).encode("utf-8")
    with _WRITE_LOCK:
        _STDOUT.write(struct.pack("=I", len(data)))
        _STDOUT.write(data)
        _STDOUT.flush()


# ---------------------------------------------------------------- validação

class HostError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
SOUNDCLOUD_HOSTS = {"soundcloud.com", "www.soundcloud.com"}
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def normalize_url(url):
    """Valida o link e o reduz a um único vídeo. Levanta HostError se não for aceito."""
    if not isinstance(url, str) or not url.strip() or len(url) > 2048:
        raise HostError("invalid_url", "Link inválido.")
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise HostError("unsupported_url", "Use um link https de YouTube ou SoundCloud.")
    if host in SOUNDCLOUD_HOSTS:
        return parsed.geturl()
    video_id = None
    if host == "youtu.be":
        video_id = parsed.path.lstrip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            video_id = (parse_qs(parsed.query).get("v") or [""])[0]
        else:
            match = re.match(r"^/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})", parsed.path)
            video_id = match.group(1) if match else None
    else:
        raise HostError("unsupported_url", "Use um link https de YouTube ou SoundCloud.")
    if not video_id or not VIDEO_ID.match(video_id):
        raise HostError("not_a_video",
                        "Abra a página de um vídeo. Playlists e canais não são suportados nesta versão.")
    return f"https://www.youtube.com/watch?v={video_id}"


FORMATS = {
    "mp3": {"kind": "audio", "codec": "mp3", "quality": "192", "ext": "mp3"},
    "m4a": {"kind": "audio", "codec": "m4a", "quality": "192", "ext": "m4a"},
    "wav": {"kind": "audio", "codec": "wav", "quality": "0", "ext": "wav"},
    "mp4-1080": {"kind": "video", "height": 1080, "ext": "mp4"},
    "mp4-720": {"kind": "video", "height": 720, "ext": "mp4"},
    "mp4-480": {"kind": "video", "height": 480, "ext": "mp4"},
}

# ---------------------------------------------------------------- ferramentas


def find_ffmpeg():
    local = APP_DIR / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if local.is_file():
        return str(local.parent)
    found = shutil.which("ffmpeg")
    return str(Path(found).parent) if found else None


def find_js_runtimes():
    """Runtimes JavaScript que o yt-dlp usa para resolver desafios do YouTube."""
    runtimes = {}
    for name in ("deno", "node", "bun"):
        local = APP_DIR / "bin" / (name + (".exe" if os.name == "nt" else ""))
        if local.is_file():
            runtimes[name] = {"path": str(local)}
        elif shutil.which(name):
            runtimes[name] = {}
    return runtimes


def ytdlp_version():
    try:
        import yt_dlp
        return yt_dlp.version.__version__
    except Exception:
        return None


def pong():
    runtimes = find_js_runtimes()
    return {"type": "pong", "host_version": HOST_VERSION,
            "python": sys.version.split()[0], "yt_dlp": ytdlp_version(),
            "ffmpeg": bool(find_ffmpeg()), "js_runtime": next(iter(runtimes), None),
            "output_dir": str(output_dir())}


ANSI = re.compile(r"\x1b\[[0-9;]*m")


def friendly_error(exc):
    text = ANSI.sub("", str(exc or "")).strip()
    low = text.lower()
    if "http error 429" in low or "too many requests" in low:
        return "rate_limited", "O YouTube limitou as requisições deste computador (HTTP 429). Aguarde alguns minutos e tente de novo."
    if "sign in to confirm" in low:
        return "bot_check", "O YouTube pediu uma verificação anti-robô. Tente de novo mais tarde."
    if "http error 403" in low:
        return "access_denied", "O YouTube recusou a solicitação (HTTP 403). Atualize o yt-dlp e tente de novo."
    if "private video" in low or "video unavailable" in low or "not available" in low:
        return "unavailable", "O vídeo está privado, removido ou indisponível na sua região."
    if "ffmpeg" in low and ("not found" in low or "not installed" in low):
        return "ffmpeg_missing", "FFmpeg não encontrado. Instale o FFmpeg e reinicie o Chrome."
    return "failed", text[:300] or "Falha desconhecida."


class _YtLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        LOG.warning("yt-dlp: %s", ANSI.sub("", str(msg)))

    def error(self, msg):
        LOG.error("yt-dlp: %s", ANSI.sub("", str(msg)))


class DownloadCancelled(Exception):
    pass


# ---------------------------------------------------------------- downloads

CANCELS = {}
CANCELS_LOCK = threading.Lock()


def build_options(fmt, outdir, hook, pp_hook):
    options = {
        "quiet": True, "no_warnings": False, "noprogress": True, "noplaylist": True,
        "logger": _YtLogger(),
        "outtmpl": str(outdir / "%(title).150B.%(ext)s"),
        "windowsfilenames": True, "overwrites": False, "continuedl": True,
        "socket_timeout": 30, "retries": 3, "fragment_retries": 3, "extractor_retries": 1,
        "progress_hooks": [hook], "postprocessor_hooks": [pp_hook],
    }
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        options["ffmpeg_location"] = ffmpeg
    runtimes = find_js_runtimes()
    if runtimes:
        options["js_runtimes"] = runtimes
    if fmt["kind"] == "audio":
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                      "preferredcodec": fmt["codec"],
                                      "preferredquality": fmt["quality"]}]
    else:
        h = fmt["height"]
        options["format"] = (f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/b[height<={h}][ext=mp4]"
                             f"/bv*[height<={h}]+ba/b[height<={h}]/b")
        options["merge_output_format"] = "mp4"
    return options


def final_path(info, outdir, started, ext):
    if info and info.get("entries"):
        info = next((e for e in info["entries"] if e), info)
    for item in (info or {}).get("requested_downloads") or []:
        candidate = item.get("filepath")
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    found = [p for p in outdir.glob(f"*.{ext}")
             if p.is_file() and p.stat().st_size > 0 and p.stat().st_mtime >= started - 2]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def run_download(job_id, url, fmt_key):
    cancel = CANCELS[job_id]
    fmt = FORMATS[fmt_key]
    started = time.time()
    state = {"title": None, "last": 0.0}
    outdir = output_dir()

    def emit_progress(percent, message, force=False, **extra):
        now = time.monotonic()
        if not force and now - state["last"] < 0.3:
            return
        state["last"] = now
        send({"type": "progress", "id": job_id, "percent": percent, "message": message,
              "title": state["title"], **extra})

    def hook(d):
        if cancel.is_set():
            raise DownloadCancelled()
        state["title"] = (d.get("info_dict") or {}).get("title") or state["title"]
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            percent = min(95, int(done * 95 / total)) if total else 0
            emit_progress(percent, "Baixando", speed=d.get("speed") or 0, eta=d.get("eta"))
        elif d.get("status") == "finished":
            emit_progress(96, "Preparando o arquivo", force=True)

    def pp_hook(d):
        if d.get("status") == "started":
            emit_progress(97, "Convertendo", force=True)

    try:
        try:
            from yt_dlp import YoutubeDL
        except ImportError:
            raise HostError("ytdlp_missing", "yt-dlp não está instalado. Execute o instalador de novo.")
        if not find_ffmpeg():
            raise HostError("ffmpeg_missing", "FFmpeg não encontrado. Instale o FFmpeg e reinicie o Chrome.")
        send({"type": "started", "id": job_id})
        LOG.info("download %s | %s | %s", job_id, fmt_key, url)
        with YoutubeDL(build_options(fmt, outdir, hook, pp_hook)) as ydl:
            info = ydl.extract_info(url, download=True)
        if cancel.is_set():
            send({"type": "cancelled", "id": job_id})
            return
        path = final_path(info, outdir, started, fmt["ext"])
        if not path:
            raise HostError("no_file", "O download terminou, mas o arquivo final não foi encontrado.")
        send({"type": "done", "id": job_id, "filename": path.name, "path": str(path),
              "size": path.stat().st_size, "title": state["title"] or (info or {}).get("title")})
        LOG.info("concluído %s | %s", job_id, path.name)
    except HostError as exc:
        send({"type": "error", "id": job_id, "code": exc.code, "message": str(exc)})
    except Exception as exc:
        if cancel.is_set() or isinstance(exc, DownloadCancelled):
            send({"type": "cancelled", "id": job_id})
            return
        code, message = friendly_error(exc)
        LOG.error("falha %s | %s | %s", job_id, code, ANSI.sub("", str(exc))[:500])
        send({"type": "error", "id": job_id, "code": code, "message": message})
    finally:
        with CANCELS_LOCK:
            CANCELS.pop(job_id, None)


def open_folder(path_value):
    outdir = output_dir()
    target = outdir
    if path_value:
        candidate = Path(str(path_value)).resolve()
        if outdir in candidate.parents and candidate.is_file():
            target = candidate
        else:
            raise HostError("invalid_path", "Caminho fora da pasta de downloads.")
    if os.name == "nt":
        if target.is_file():
            subprocess.Popen(["explorer", f"/select,{target}"])
        else:
            os.startfile(str(target))  # noqa: S606 - caminho validado acima
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(target)] if target.is_file() else ["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target.parent if target.is_file() else target)])


def handle(message, executor):
    cmd = message.get("cmd")
    job_id = str(message.get("id") or "")[:64]
    if cmd == "ping":
        send(pong())
    elif cmd == "download":
        if not job_id:
            raise HostError("invalid_request", "Pedido sem identificador.")
        fmt_key = message.get("format")
        if fmt_key not in FORMATS:
            raise HostError("invalid_format", "Formato não suportado.")
        url = normalize_url(message.get("url"))
        with CANCELS_LOCK:
            if job_id in CANCELS:
                raise HostError("duplicate", "Este download já está em andamento.")
            CANCELS[job_id] = threading.Event()
        executor.submit(run_download, job_id, url, fmt_key)
    elif cmd == "cancel":
        with CANCELS_LOCK:
            flag = CANCELS.get(job_id)
        if flag:
            flag.set()
    elif cmd == "open_folder":
        open_folder(message.get("path"))
    else:
        raise HostError("unknown_command", "Comando desconhecido.")


def selftest():
    info = pong()
    print(json.dumps(info, ensure_ascii=False, indent=2))
    problems = []
    if not info["yt_dlp"]:
        problems.append("yt-dlp não instalado")
    if not info["ffmpeg"]:
        problems.append("FFmpeg não encontrado (winget install Gyan.FFmpeg)")
    if not info["js_runtime"]:
        problems.append("nenhum runtime JavaScript (winget install DenoLand.Deno)")
    for item in problems:
        print("ATENÇÃO:", item)
    return 1 if problems else 0


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if os.name == "nt":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    sys.stdout = sys.stderr  # nenhum print acidental pode corromper o protocolo
    LOG.info("host iniciado v%s", HOST_VERSION)
    executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="download")
    while True:
        try:
            message = read_message()
        except Exception as exc:
            LOG.error("mensagem inválida: %s", exc)
            break
        if message is None:
            break
        try:
            handle(message, executor)
        except HostError as exc:
            send({"type": "error", "id": message.get("id"), "code": exc.code, "message": str(exc)})
        except Exception as exc:
            LOG.exception("erro interno")
            send({"type": "error", "id": message.get("id"), "code": "internal", "message": str(exc)[:200]})
    with CANCELS_LOCK:
        for flag in CANCELS.values():
            flag.set()
    LOG.info("host encerrado")
    os._exit(0)


if __name__ == "__main__":
    main()
