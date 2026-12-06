from threading import Event

from app import create_app
from app.jobs.manager import JobManager
from app.routes import api
from app.services.youtube_service import YouTubeAuthRequired


def test_folder_delivery_streams_playlist_files_in_order(monkeypatch, tmp_path):
    app = create_app({
        "TESTING": True,
        "STORAGE_DIR": str(tmp_path / "media"),
        "DATABASE_PATH": str(tmp_path / "history.sqlite3"),
    })
    app.config["CLOUD_MODE"] = True
    manager = JobManager(workers=1)
    monkeypatch.setattr(api, "job_manager", manager)
    second_started = Event()
    release = Event()
    attempted = []

    def download(_url, name, destination, media_format, *_args, **_kwargs):
        position = int(name.split(" - ")[0])
        attempted.append(position)
        if position == 2:
            second_started.set()
            assert release.wait(10)
            raise YouTubeAuthRequired()
        path = destination / f"{name}.{media_format}"
        path.write_bytes(b"audio")
        return path

    monkeypatch.setattr(manager.youtube, "download_media", download)
    client = app.test_client()
    tracks = [{"url": "https://www.youtube.com/watch?v=Uec6DC3-ffU", "position": i, "title": f"Faixa {i}"}
              for i in range(1, 9)]
    try:
        response = client.post("/api/youtube/playlist/downloads", json={
            "playlist_id": "PLsample", "tracks": tracks, "delivery": "folder",
        })
        assert response.status_code == 202
        url = "/api/jobs/" + response.json["job"]["id"]
        assert second_started.wait(10)
        state = client.get(url).json
        assert state["status"] == "running"
        assert "playlist_files" not in state
        first, = state["files"]
        assert first["filename"] == "001 - Faixa 1.mp3"
        assert client.get(first["download_url"]).data == b"audio"
        assert client.get(url + "/files/1").status_code == 404
    finally:
        release.set()
        manager.executor.shutdown()

    state = client.get(url).json
    assert state["status"] == "completed"
    assert attempted == list(range(1, 9))
    assert state["completed_count"] == 7
    report = state["files"][-1]
    assert report["filename"] == "_falhas.txt"
    assert "Faixa 2" in client.get(report["download_url"]).get_data(as_text=True)
    assert not list((tmp_path / "media").glob("*.zip"))
