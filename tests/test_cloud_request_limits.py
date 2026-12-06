from app import create_app
from app.routes import api


def test_playlist_polling_does_not_spend_post_limit(monkeypatch, tmp_path):
    monkeypatch.setenv("GROOVECATCH_CLOUD", "1")
    monkeypatch.setenv("GROOVECATCH_SECRET_KEY", "local-test-only")
    app = create_app({
        "TESTING": True,
        "STORAGE_DIR": str(tmp_path / "media"),
        "DATABASE_PATH": str(tmp_path / "history.sqlite3"),
    })
    monkeypatch.setattr(api.job_manager, "active_count", lambda: 0)
    monkeypatch.setattr(api.job_manager, "get", lambda job_id: {"id": job_id, "status": "running"})
    monkeypatch.setattr(api.job_manager, "submit_youtube_playlist", lambda *args: {"id": "test"})
    client = app.test_client()
    endpoint = "/api/youtube/playlist/downloads"
    payload = {"playlist_id": "PLsample", "tracks": [
        {"url": "https://www.youtube.com/watch?v=Uec6DC3-ffU", "position": 1}
    ]}

    assert client.post(endpoint, json=payload).status_code == 202
    for _ in range(32):
        assert client.get("/api/jobs/test").status_code == 200
    for _ in range(14):
        assert client.post(endpoint, json=payload).status_code == 202
    assert client.post(endpoint, json=payload).status_code == 429
    for _ in range(58):
        assert client.get("/api/jobs/test").status_code == 200
    assert client.get("/api/jobs/test").status_code == 429
