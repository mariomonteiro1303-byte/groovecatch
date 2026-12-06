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
