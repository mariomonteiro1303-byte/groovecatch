"""Diagnósticos de dependências, estado de execução e recursos do sistema."""
import shutil
import sys
import os
import time
from importlib import metadata
from pathlib import Path


def run_diagnostics():
    """Retorna verificações locais e estado da aplicação sem expor credenciais."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")

    # Espaço livre no diretório de storage.
    try:
        storage_dir = Path(os.environ.get("GROOVECATCH_STORAGE", ""))
        if not storage_dir:
            root = Path(__file__).resolve().parent.parent
            storage_dir = root / "storage"
        if storage_dir.exists():
            total, used, free = shutil.disk_usage(storage_dir)
            free_gb = round(free / (1024**3), 2)
        else:
            free_gb = None
    except Exception:
        free_gb = None

    checks = [
        {"name": "Python", "ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
        {"name": "yt-dlp", "ok": _has_module("yt_dlp"), "detail": _package_version("yt-dlp")},
        {"name": "yt-dlp-ejs", "ok": _has_module("yt_dlp_ejs"), "detail": _package_version("yt-dlp-ejs")},
        {"name": "Deno", "ok": bool(shutil.which("deno")), "detail": shutil.which("deno") or "Não encontrado no PATH"},
        {"name": "FFmpeg", "ok": bool(ffmpeg), "detail": ffmpeg or "Não encontrado no PATH"},
        {"name": "FFprobe", "ok": bool(ffprobe), "detail": ffprobe or "Não encontrado no PATH"},
        {"name": "Spotify", "ok": True, "detail": "oEmbed público · sem Client ID/Secret"},
        {"name": "Espaço em storage", "ok": free_gb is not None, "detail": f"{free_gb} GB livres" if free_gb else "Não disponível"},
    ]

    result = {"checks": checks}

    # Informações de execução (não sensíveis).
    try:
        from app.jobs.manager import job_manager
        from app.services.youtube_policy import remaining_cooldown, ytdlp_version
        result["yt_dlp_version"] = ytdlp_version()
        result["active_jobs"] = job_manager.active_count()
        result["remaining_youtube_cooldown"] = remaining_cooldown()
    except Exception:
        pass

    return result


def ytdlp_version():
    """Retorna a versão do yt-dlp instalado."""
    try:
        import yt_dlp
        return yt_dlp.version.__version__
    except Exception:
        return None


def _has_module(name):
    """Confere importação sem executar serviços externos."""
    try:
        __import__(name)
        return True
    except ImportError:
        return False


def _package_version(package):
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return "Não instalado"