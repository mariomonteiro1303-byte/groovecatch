"""Testes do programa local e do instalador (sem rede, sem Chrome, sem yt-dlp real)."""
import base64
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp(prefix="gc_test_")
os.environ["GROOVECATCH_LOG_DIR"] = os.path.join(TMP, "logs")
os.environ["GROOVECATCH_OUTPUT_DIR"] = os.path.join(TMP, "out")
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT))

import groovecatch_host as host  # noqa: E402
import install  # noqa: E402


class NormalizeUrlTests(unittest.TestCase):
    def test_short_link_with_mix_list_keeps_only_video(self):
        url = host.normalize_url("https://youtu.be/stK-q7I95AY?list=RDMM")
        self.assertEqual(url, "https://www.youtube.com/watch?v=stK-q7I95AY")

    def test_watch_with_playlist_params(self):
        url = host.normalize_url("https://www.youtube.com/watch?v=Uec6DC3-ffU&list=RDMMUec6DC3-ffU&index=2")
        self.assertEqual(url, "https://www.youtube.com/watch?v=Uec6DC3-ffU")

    def test_shorts_music_and_mobile(self):
        for raw in ("https://www.youtube.com/shorts/Uec6DC3-ffU",
                    "https://music.youtube.com/watch?v=Uec6DC3-ffU",
                    "https://m.youtube.com/watch?v=Uec6DC3-ffU"):
            self.assertEqual(host.normalize_url(raw), "https://www.youtube.com/watch?v=Uec6DC3-ffU")

    def test_soundcloud_passes(self):
        self.assertTrue(host.normalize_url("https://soundcloud.com/artista/faixa").startswith("https://soundcloud.com/"))

    def test_rejections(self):
        cases = {
            "http://youtu.be/Uec6DC3-ffU": "unsupported_url",
            "https://youtube.com.evil.example/watch?v=Uec6DC3-ffU": "unsupported_url",
            "https://user:pw@www.youtube.com/watch?v=Uec6DC3-ffU": "unsupported_url",
            "https://www.youtube.com:8443/watch?v=Uec6DC3-ffU": "unsupported_url",
            "https://example.com/video": "unsupported_url",
            "file:///C:/Windows/win.ini": "unsupported_url",
            "https://www.youtube.com/playlist?list=PL1234567890": "not_a_video",
            "https://www.youtube.com/@canal": "not_a_video",
            "https://www.youtube.com/watch?v=curto": "not_a_video",
        }
        for raw, code in cases.items():
            with self.subTest(raw=raw):
                with self.assertRaises(host.HostError) as ctx:
                    host.normalize_url(raw)
                self.assertEqual(ctx.exception.code, code)

    def test_non_string_and_huge(self):
        for raw in (None, 123, "", "x" * 3000):
            with self.assertRaises(host.HostError):
                host.normalize_url(raw)


class OptionsAndErrorsTests(unittest.TestCase):
    def test_audio_options(self):
        opts = host.build_options(host.FORMATS["mp3"], Path(TMP), lambda d: None, lambda d: None)
        self.assertEqual(opts["format"], "bestaudio/best")
        self.assertEqual(opts["postprocessors"][0]["preferredcodec"], "mp3")
        self.assertTrue(opts["noplaylist"])
        self.assertEqual(opts["socket_timeout"], 30)

    def test_video_options_respect_height(self):
        opts = host.build_options(host.FORMATS["mp4-720"], Path(TMP), lambda d: None, lambda d: None)
        self.assertIn("height<=720", opts["format"])
        self.assertEqual(opts["merge_output_format"], "mp4")

    def test_friendly_errors(self):
        cases = {
            "ERROR: HTTP Error 429: Too Many Requests": "rate_limited",
            "Sign in to confirm you\u2019re not a bot": "bot_check",
            "HTTP Error 403: Forbidden": "access_denied",
            "Private video. Sign in if you've been granted access": "unavailable",
            "\x1b[0;31mERROR:\x1b[0m something odd": "failed",
        }
        for text, code in cases.items():
            with self.subTest(text=text):
                got, message = host.friendly_error(RuntimeError(text))
                self.assertEqual(got, code)
                self.assertNotIn("\x1b", message)

    def test_final_path_fallback(self):
        out = Path(TMP) / "fallback"
        out.mkdir(exist_ok=True)
        file = out / "Faixa.mp3"
        file.write_bytes(b"x" * 10)
        self.assertEqual(host.final_path({}, out, 0, "mp3"), file)
        self.assertIsNone(host.final_path({}, out, 0, "wav"))


def _fake_yt_dlp(outdir_hint, behavior):
    module = types.ModuleType("yt_dlp")

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=True):
            info = {"title": "Faixa de Teste"}
            for hook in self.opts["progress_hooks"]:
                hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100,
                      "speed": 1000, "eta": 3, "info_dict": info})
            if behavior == "fail429":
                raise RuntimeError("ERROR: [youtube] x: Unable to download webpage: HTTP Error 429: Too Many Requests")
            for hook in self.opts["progress_hooks"]:
                hook({"status": "finished", "info_dict": info})
            for hook in self.opts["postprocessor_hooks"]:
                hook({"status": "started"})
            target = Path(self.opts["outtmpl"]).parent / "Faixa de Teste.mp3"
            target.write_bytes(b"audio" * 100)
            info["requested_downloads"] = [{"filepath": str(target)}]
            return info

    module.YoutubeDL = FakeYDL
    module.version = types.SimpleNamespace(__version__="0.0-fake")
    return module


class RunDownloadTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self._send, self._ffmpeg = host.send, host.find_ffmpeg
        host.send = self.sent.append
        host.find_ffmpeg = lambda: "/fake/bin"
        self._saved = sys.modules.get("yt_dlp")

    def tearDown(self):
        host.send, host.find_ffmpeg = self._send, self._ffmpeg
        if self._saved is None:
            sys.modules.pop("yt_dlp", None)
        else:
            sys.modules["yt_dlp"] = self._saved
        host.CANCELS.clear()

    def _run(self, behavior, cancelled=False):
        sys.modules["yt_dlp"] = _fake_yt_dlp(None, behavior)
        host.CANCELS["job1"] = threading.Event()
        if cancelled:
            host.CANCELS["job1"].set()
        host.run_download("job1", "https://www.youtube.com/watch?v=Uec6DC3-ffU", "mp3")
        return [m["type"] for m in self.sent]

    def test_success_flow(self):
        types_seen = self._run("ok")
        self.assertEqual(types_seen[0], "started")
        self.assertIn("progress", types_seen)
        self.assertEqual(types_seen[-1], "done")
        done = self.sent[-1]
        self.assertEqual(done["filename"], "Faixa de Teste.mp3")
        self.assertEqual(done["title"], "Faixa de Teste")
        self.assertGreater(done["size"], 0)

    def test_rate_limit_maps_to_friendly_error(self):
        types_seen = self._run("fail429")
        self.assertEqual(types_seen[-1], "error")
        self.assertEqual(self.sent[-1]["code"], "rate_limited")

    def test_cancel_before_first_progress(self):
        types_seen = self._run("ok", cancelled=True)
        self.assertEqual(types_seen[-1], "cancelled")
        self.assertNotIn("done", types_seen)

    def test_missing_ffmpeg(self):
        host.find_ffmpeg = lambda: None
        types_seen = self._run("ok")
        self.assertEqual(types_seen, ["error"])
        self.assertEqual(self.sent[0]["code"], "ffmpeg_missing")


class ProtocolTests(unittest.TestCase):
    """Sobe o host de verdade e conversa pelo protocolo do Native Messaging."""

    def _talk(self, messages):
        env = dict(os.environ)
        proc = subprocess.Popen([sys.executable, str(ROOT / "host" / "groovecatch_host.py")],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        for message in messages:
            data = json.dumps(message).encode()
            proc.stdin.write(struct.pack("=I", len(data)) + data)
        proc.stdin.flush()
        replies = []
        for _ in messages:
            raw = proc.stdout.read(4)
            self.assertEqual(len(raw), 4, "o host fechou sem responder")
            (length,) = struct.unpack("=I", raw)
            replies.append(json.loads(proc.stdout.read(length)))
        proc.stdin.close()
        self.assertEqual(proc.wait(timeout=10), 0)
        self.assertEqual(proc.stdout.read(), b"", "sobrou lixo no stdout")
        proc.stdout.close()
        return replies

    def test_ping_and_validation_errors(self):
        pong, bad_url, bad_format, unknown = self._talk([
            {"cmd": "ping"},
            {"cmd": "download", "id": "a", "url": "https://example.com/x", "format": "mp3"},
            {"cmd": "download", "id": "b", "url": "https://youtu.be/Uec6DC3-ffU", "format": "exe"},
            {"cmd": "rm -rf"},
        ])
        self.assertEqual(pong["type"], "pong")
        self.assertIn("output_dir", pong)
        self.assertEqual(bad_url["code"], "unsupported_url")
        self.assertEqual(bad_format["code"], "invalid_format")
        self.assertEqual(unknown["code"], "unknown_command")

    def test_open_folder_rejects_outside_path(self):
        (reply,) = self._talk([{"cmd": "open_folder", "path": "C:/Windows/System32/cmd.exe"}])
        self.assertEqual(reply["code"], "invalid_path")


class ExtensionAndInstallerTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))

    def test_extension_id_matches_installer(self):
        der = base64.b64decode(self.manifest["key"])
        digest = hashlib.sha256(der).hexdigest()[:32]
        ext_id = "".join(chr(ord("a") + int(c, 16)) for c in digest)
        self.assertEqual(ext_id, install.EXTENSION_ID)

    def test_native_manifest(self):
        native = install.build_manifest(Path("C:/x/host.bat"))
        self.assertEqual(native["name"], "com.groovecatch.host")
        self.assertEqual(native["type"], "stdio")
        self.assertEqual(native["allowed_origins"], [f"chrome-extension://{install.EXTENSION_ID}/"])

    def test_extension_manifest(self):
        self.assertEqual(self.manifest["manifest_version"], 3)
        self.assertIn("nativeMessaging", self.manifest["permissions"])
        self.assertNotIn("host_permissions", self.manifest)
        for icon in self.manifest["icons"].values():
            self.assertTrue((ROOT / "extension" / icon).is_file())

    def test_host_name_consistent_everywhere(self):
        background = (ROOT / "extension" / "background.js").read_text(encoding="utf-8")
        self.assertIn(f'"{install.HOST_NAME}"', background)


if __name__ == "__main__":
    unittest.main(verbosity=2)
