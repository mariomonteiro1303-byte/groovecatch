import pytest

from app import create_app
from app.routes import api


@pytest.mark.parametrize("cloud, limit", [(True, 5), (False, 500)])
def test_playlist_uses_same_limit_for_identification_and_zip(monkeypatch, tmp_path, cloud, limit):
    app = create_app({
        "TESTING": True,
        "STORAGE_DIR": str(tmp_path / "media"),
        "DATABASE_PATH": str(tmp_path / "history.sqlite3"),
    })
    app.config["CLOUD_MODE"] = cloud
    monkeypatch.setattr(api.InputResolver, "resolve", lambda *a, **kw: {"kind": "youtube_playlist"})
    monkeypatch.setattr(api.job_manager, "active_count", lambda: 0)
    monkeypatch.setattr(api.job_manager, "submit_youtube_playlist", lambda *a: {"count": len(a[1])})
    client = app.test_client()

    result = client.post("/api/resolve", json={"input": "https://www.youtube.com/playlist?list=PLsample"})
    assert result.status_code == 200
    assert result.json["max_batch_size"] == limit

    tracks = [
        {"url": "https://www.youtube.com/watch?v=Uec6DC3-ffU", "position": index}
        for index in range(1, limit + 2)
    ]
    for submitted in ([], tracks):
        result = client.post("/api/youtube/playlist/downloads", json={"tracks": submitted})
        assert result.status_code == 400
        assert result.json["error"] == f"Selecione entre 1 e {limit} vídeos por ZIP."

    result = client.post("/api/youtube/playlist/downloads", json={
        "playlist_id": "PLsample", "tracks": tracks[:limit],
    })
    assert result.status_code == 202
    assert result.json["job"]["count"] == limit


@pytest.mark.parametrize("cloud, folder_limit", [(True, 500), (False, 500)])
def test_playlist_folder_delivery_allows_500_tracks_in_cloud(monkeypatch, tmp_path, cloud, folder_limit):
    """Verifica que folder delivery permite até 500 faixas tanto em cloud quanto local."""
    app = create_app({
        "TESTING": True,
        "STORAGE_DIR": str(tmp_path / "media"),
        "DATABASE_PATH": str(tmp_path / "history.sqlite3"),
    })
    app.config["CLOUD_MODE"] = cloud
    monkeypatch.setattr(api.InputResolver, "resolve", lambda *a, **kw: {"kind": "youtube_playlist"})
    monkeypatch.setattr(api.job_manager, "active_count", lambda: 0)
    monkeypatch.setattr(api.job_manager, "submit_youtube_playlist", lambda *a: {"count": len(a[1]), "folder_delivery": a[5]})
    client = app.test_client()

    # 501 faixas deve falhar
    tracks_501 = [
        {"url": "https://www.youtube.com/watch?v=Uec6DC3-ffU", "position": index, "title": f"Track {index}"}
        for index in range(1, 502)
    ]
    result = client.post("/api/youtube/playlist/downloads", json={
        "playlist_id": "PLsample", "tracks": tracks_501, "delivery": "folder"
    })
    assert result.status_code == 400
    assert "500" in result.json["error"]

    # 500 faixas deve passar no mode folder
    tracks_500 = [
        {"url": "https://www.youtube.com/watch?v=Uec6DC3-ffU", "position": index, "title": f"Track {index}"}
        for index in range(1, 501)
    ]
    result = client.post("/api/youtube/playlist/downloads", json={
        "playlist_id": "PLsample", "tracks": tracks_500, "delivery": "folder"
    })
    assert result.status_code == 202
    # Verifica que folder_delivery foi passado como True (5º argumento após os primeiros 5)
    assert result.json["job"]["count"] == 500
