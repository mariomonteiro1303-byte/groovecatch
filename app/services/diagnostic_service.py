"""Diagnósticos de dependências, estado de execução e recursos do sistema."""
import shutil
import sys
from importlib import metadata


def run_diagnostics(storage_dir):
    """Retorna verificações locais e estado da aplicação sem expor credenciais."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    yt_dlp_version = _package_version("yt-dlp")

    # Espaço livre no diretório de storage.
    try:
        free_gb = round(shutil.disk_usage(storage_dir).free / (1024**3), 2)
    except OSError:
        free_gb = None

    checks = [
        {"name": "Python", "ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
        {"name": "yt-dlp", "ok": _has_module("yt_dlp"), "detail": yt_dlp_version},
        {"name": "yt-dlp-ejs", "ok": _has_module("yt_dlp_ejs"), "detail": _package_version("yt-dlp-ejs")},
        {"name": "Deno", "ok": bool(shutil.which("deno")), "detail": shutil.which("deno") or "Não encontrado no PATH"},
        {"name": "FFmpeg", "ok": bool(ffmpeg), "detail": ffmpeg or "Não encontrado no PATH"},
        {"name": "FFprobe", "ok": bool(ffprobe), "detail": ffprobe or "Não encontrado no PATH"},
        {"name": "Spotify", "ok": True, "detail": "oEmbed público · sem Client ID/Secret"},
        {"name": "Espaço em storage", "ok": free_gb is not None, "detail": f"{free_gb} GB livres" if free_gb is not None else "Não disponível"},
    ]

    return {"checks": checks, "yt_dlp_version": yt_dlp_version}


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
