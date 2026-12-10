"""Classifica Spotify, URLs de mídia genéricas e pesquisas textuais."""
from urllib.parse import urlparse
import re
from app.services.spotify_service import SpotifyService
from app.services.media_service import MediaService
from app.services.youtube_service import YouTubeService, YouTubeAuthRequired
from app.services.match_service import MatchService
from app.services.youtube_playlist_service import playlist_id, load_playlist, youtube_video_id


class InputResolver:
    """Um único ponto de entrada para todas as fontes suportadas pelo GrooveCatch."""

    def resolve(self, value, storage_dir, cookie_browser=None):
        value = (value or "").strip()
        if not value:
            raise ValueError("Cole um link ou digite o nome da música.")

        parsed = urlparse(value)
        host = (parsed.netloc or "").lower().removeprefix("www.")
        if host in {"open.spotify.com", "spotify.link"}:
            spotify = SpotifyService().load(value)
            tracks = spotify["tracks"]
            # Faixa individual mantém a experiência validada. Coleções NÃO fazem 51 buscas no YouTube aqui.
            if spotify["item_type"] == "track":
                matcher = MatchService(storage_dir)
                tracks[0]["candidates"] = matcher.candidates(tracks[0], limit=1, cookie_browser=cookie_browser)
            return {"kind": "spotify", "tracks": tracks, "count": len(tracks), "credentials_required": False,
                    "item_type": spotify["item_type"], "collection_title": spotify.get("title") or "Coleção Spotify",
                    "collection_thumbnail": spotify.get("thumbnail") or "", "lazy_matching": spotify["item_type"] != "track"}

        # Um vídeo com &list= continua sendo um vídeo. Isso inclui mixes RD/RDMM.
        # Retira parâmetros de playlist apenas para a identificação individual.
        video_id = youtube_video_id(value)
        if video_id:
            video_url = f"https://www.youtube.com/watch?v={video_id}"
            try:
                media = MediaService().inspect(video_url, cookie_browser=cookie_browser)
            except YouTubeAuthRequired:
                # Fallback: busca versão pública quando o vídeo exige autenticação
                title = _extract_title_from_url(value)
                if title:
                    candidates = YouTubeService().search(title, limit=5, cookie_browser=cookie_browser)
                    if candidates:
                        return {"kind": "search", "query": title, "candidates": candidates, "fallback": True}
                raise
            return {"kind": "media_url", "media": media, "message": "YouTube identificado."}

        # Apenas URLs de coleção sem um vídeo explícito seguem para playlists.
        if playlist_id(value):
            return load_playlist(value, cookie_browser=cookie_browser)

        # Qualquer URL HTTP(S) passa pelo yt-dlp. Isso evita manter regras frágeis por rede.
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            try:
                media = MediaService().inspect(value, cookie_browser=cookie_browser)
            except YouTubeAuthRequired:
                # Fallback: busca versão pública quando o vídeo exige autenticação
                if "youtube.com" in parsed.netloc or "youtu.be" in parsed.netloc:
                    title = _extract_title_from_url(value)
                    if title:
                        candidates = YouTubeService().search(title, limit=5, cookie_browser=cookie_browser)
                        if candidates:
                            return {"kind": "search", "query": title, "candidates": candidates, "fallback": True}
                raise
            return {"kind": "media_url", "media": media, "message": f"{media['platform']} identificado."}

        return {"kind": "search", "query": value, "candidates": YouTubeService().search(value, cookie_browser=cookie_browser)}


def _extract_title_from_url(url):
    """Extrai possível título do vídeo da URL do YouTube."""
    # Tenta extrair do parâmetro 'v' ou do path
    parsed = urlparse(url)
    if parsed.netloc in {"youtube.com", "www.youtube.com", "music.youtube.com"}:
        # URL padrão: watch?v=VIDEO_ID
        query = parsed.query
        for param in query.split("&"):
            if param.startswith("v="):
                return param[2:]  # Retorna o ID, será usado na busca
    elif parsed.netloc in {"youtu.be"}:
        # URL curta: youtu.be/VIDEO_ID
        return parsed.path.lstrip("/")
    return None
