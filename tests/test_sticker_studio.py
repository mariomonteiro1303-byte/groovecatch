import json
import shutil
import subprocess

import pytest

from app.services.sticker_studio import DURATIONS, compose_mp4, export_audio, export_still


def probe(path):
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path),
    ], timeout=20)
    return json.loads(result)


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        pytest.skip("FFmpeg e FFprobe são necessários para os testes de exportação.")
    root = tmp_path_factory.mktemp("sticker-inputs")
    inputs = [
        ("color=red:s=160x120", ["-frames:v", "1"], root / "test.png"),
        ("testsrc2=s=160x120:r=15:d=1", ["-c:v", "libx264"], root / "test.mp4"),
        ("sine=frequency=440:duration=1", [], root / "test.wav"),
    ]
    for source, options, path in inputs:
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", source, *options, str(path)],
            check=True, timeout=20,
        )
    return [path for _, _, path in inputs]


@pytest.mark.parametrize("seconds", DURATIONS)
@pytest.mark.parametrize("animated", [False, True])
def test_square_mp4(media, tmp_path, seconds, animated):
    image, animation, audio = media
    output = compose_mp4(animation if animated else image, audio, tmp_path, seconds, animated=animated)
    data = probe(output)
    video, sound = data["streams"]
    assert (video["width"], video["height"]) == (512, 512)
    assert (video["codec_name"], video["pix_fmt"], video["avg_frame_rate"]) == ("h264", "yuv420p", "30/1")
    assert (sound["codec_name"], sound["sample_rate"], sound["channels"]) == ("aac", "48000", 1)
    assert float(data["format"]["duration"]) == pytest.approx(seconds, abs=0.1)
    content = output.read_bytes()
    assert 0 < content.find(b"moov") < content.find(b"mdat")


def test_separate_exports_and_static_webp(media, tmp_path):
    image, _, audio = media
    for webp, codec in [(False, "png"), (True, "webp")]:
        stream, = probe(export_still(image, tmp_path, webp=webp))["streams"]
        assert (stream["codec_name"], stream["width"], stream["height"]) == (codec, 512, 512)
        assert stream["pix_fmt"] in {"rgba", "yuva420p", "argb", "bgra"}
    separate = probe(export_audio(audio, tmp_path, 3))
    stream, = separate["streams"]
    assert (stream["codec_name"], stream["sample_rate"], stream["channels"]) == ("pcm_s16le", "48000", 1)
    assert float(separate["format"]["duration"]) == pytest.approx(3)


def test_invalid_duration_rejected_before_export(tmp_path):
    with pytest.raises(ValueError, match="3, 5 ou 10"):
        compose_mp4("image.png", "audio.wav", tmp_path, 4)
    assert not list(tmp_path.iterdir())
