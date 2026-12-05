from collections import namedtuple
from pathlib import Path

from app import create_app
from app.routes import api
from app.services import diagnostic_service


def test_diagnostics_reports_runtime_and_configured_storage(monkeypatch, tmp_path):
    storage = tmp_path / "custom-storage"
    app = create_app({
        "TESTING": True,
        "STORAGE_DIR": str(storage),
        "DATABASE_PATH": str(tmp_path / "history.sqlite3"),
    })

    def disk_usage(directory):
        assert Path(directory) == storage
        return namedtuple("DiskUsage", ["free"])(0)

    monkeypatch.setattr(diagnostic_service.shutil, "disk_usage", disk_usage)
    monkeypatch.setattr(api.job_manager, "active_count", lambda: 2)
    monkeypatch.setattr(api, "remaining_cooldown", lambda: 42)

    response = app.test_client().get("/api/diagnostics")
    assert response.status_code == 200
    data = response.get_json()
    assert data["active_jobs"] == 2
    assert data["remaining_youtube_cooldown"] == 42
    checks = {check["name"]: check for check in data["checks"]}
    assert data["yt_dlp_version"] == checks["yt-dlp"]["detail"]
    assert checks["Espaço em storage"]["ok"]
    assert checks["Espaço em storage"]["detail"] == "0.0 GB livres"
