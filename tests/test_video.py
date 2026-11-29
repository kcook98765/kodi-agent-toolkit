from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from kodi_agent_toolkit import video
from kodi_agent_toolkit.media_production import produce


class VideoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)

    def test_sidecar_preserves_explicit_monotonic_text(self) -> None:
        sidecar = self.root / "progress.jsonl"
        video.comment(
            sidecar, "Reproduced the navigation defect.", ms=100, started_at=None
        )
        video.comment(sidecar, "Static validation passed.", ms=1300, started_at=None)
        self.assertEqual([cue["ms"] for cue in video.read_cues(sidecar)], [100, 1300])
        for offset, text in [
            (1200, "Out of order"),
            (1400, "Markup {\\an5}"),
            (1400, "Two\nlines"),
        ]:
            with self.assertRaises(ValueError):
                video.comment(sidecar, text, ms=offset, started_at=None)
        if os.name != "nt":
            self.assertEqual(sidecar.stat().st_mode & 0o077, 0)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable"
    )
    def test_composition_preserves_originals_order_and_caption_timing(self) -> None:
        capabilities = {}
        for flag in ("-filters", "-encoders"):
            capabilities[flag] = subprocess.check_output(
                ["ffmpeg", "-hide_banner", flag],
                stderr=subprocess.STDOUT,
                timeout=15,
            )
        if (
            b" subtitles " not in capabilities["-filters"]
            or b" libx264 " not in capabilities["-encoders"]
        ):
            self.skipTest("FFmpeg subtitles filter or libx264 unavailable")
        originals = [self.root / "one.mp4", self.root / "two.mp4"]
        for color, path in zip(("red", "blue"), originals):
            subprocess.run(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c={color}:s=640x360:r=2:d=2",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "1",
                    "-pix_fmt",
                    "yuv420p",
                    str(path),
                ],
                check=True,
                timeout=15,
            )
        original_digests = [sha256(path.read_bytes()).hexdigest() for path in originals]
        sidecar = self.root / "progress.jsonl"
        video.comment(
            sidecar, "Verified the corrected behavior.", ms=500, started_at=None
        )
        manifest = self.root / "session.json"
        manifest.write_text(
            json.dumps(
                {
                    "segments": [
                        {"video": "one.mp4"},
                        {"video": "two.mp4", "comments": "progress.jsonl"},
                    ]
                }
            )
        )
        for captions in (False, True):
            output = self.root / f"composed-{captions}.mp4"
            result = video.compose(manifest, output, captions=captions)
            self.assertEqual(result["timeline"][1]["output_ms"], 2000)
            self.assertEqual((result["duration"], result["audio_streams"]), (4, 0))
            self.assertEqual(
                (result["width"], result["height"]), (640, 440 if captions else 360)
            )
            self.assertEqual(result["fps"], "2/1")
            if os.name != "nt":
                self.assertEqual(output.stat().st_mode & 0o077, 0)
            with self.assertRaisesRegex(ValueError, "unused local output"):
                video.compose(manifest, output, captions=captions)
            if captions:
                before, after = (
                    self.read_band(output, stamp) for stamp in ("1.0", "3.0")
                )
                self.assertLess(max(before), 64)
                self.assertGreater(max(after), 200)
        self.assertEqual(
            [sha256(path.read_bytes()).hexdigest() for path in originals],
            original_digests,
        )

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable"
    )
    def test_private_media_package_binds_receipts_and_derivatives(self) -> None:
        capabilities = subprocess.check_output(
            ["ffmpeg", "-hide_banner", "-filters"], stderr=subprocess.STDOUT, timeout=15
        )
        encoders = subprocess.check_output(
            ["ffmpeg", "-hide_banner", "-encoders"], stderr=subprocess.STDOUT, timeout=15
        )
        if any(name not in capabilities for name in (b" drawtext ", b" subtitles ")) or b" libx264 " not in encoders:
            self.skipTest("FFmpeg card, caption or encoding support unavailable")
        original = self.root / "original.mp4"
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                "color=c=blue:s=640x360:r=5:d=4", "-c:v", "libx264", "-threads", "1",
                "-pix_fmt", "yuv420p", str(original),
            ],
            check=True, timeout=15,
        )
        digest = sha256(original.read_bytes()).hexdigest()
        receipt = self.root / "receipt.json"
        expected = {
            "recording": "a" * 32, "sha256": digest, "started_at": "2026-11-28T12:00:00+00:00",
            "duration_seconds": 4, "width": 640, "height": 360, "fps": 5,
            "bytes": original.stat().st_size,
        }
        receipt.write_text(json.dumps(expected))
        sidecar = self.root / "captions.jsonl"
        video.comment(sidecar, "A caption spans the retained range.", ms=500, started_at=None)
        plan = self.root / "plan.json"
        plan.write_text(json.dumps({
            "addon": "skin.fixture", "addon_version": "1.0.0", "kodi_version": "21.3",
            "recording_date": "2026-11-28", "title": {"text": "Fixture", "duration_ms": 1000},
            "closing": {"text": "End", "duration_ms": 1000}, "captions": True,
            "segments": [{"video": original.name, "receipt": receipt.name,
                          "comments": sidecar.name, "start_ms": 1000, "end_ms": 3000}],
            "poster_ms": 2000, "screenshots": [{"output_ms": 2000}],
        }))
        output = self.root / "package"
        result = produce(plan, output)
        self.assertEqual(result["recordings"][0]["recording"], expected["recording"])
        self.assertEqual(result["recordings"][0]["started_at"], expected["started_at"])
        self.assertEqual(result["recordings"][0]["receipt_sha256"], sha256(receipt.read_bytes()).hexdigest())
        self.assertEqual(result["recordings"][0]["output_ms"], 1000)
        self.assertEqual(result["recordings"][0]["duration_ms"], 2000)
        self.assertEqual([row["kind"] for row in result["assets"]], ["video", "poster", "video_frame"])
        self.assertEqual(result["assets"][0]["duration_seconds"], 4.0)
        for asset in result["assets"]:
            self.assertEqual(sha256((output / asset["file"]).read_bytes()).hexdigest(), asset["sha256"])
        self.assertEqual(sha256(original.read_bytes()).hexdigest(), digest)
        self.assertEqual(json.loads(receipt.read_bytes()), expected)
        self.assertEqual(video.read_cues(sidecar)[0]["ms"], 500)
        receipt.write_text(json.dumps({**expected, "sha256": "b" * 64}))
        refused = self.root / "refused"
        with self.assertRaisesRegex(ValueError, "checksum"):
            produce(plan, refused)
        self.assertFalse(refused.exists())

        local_plan = json.loads(plan.read_text())
        local_plan["segments"][0]["receipt"] = None
        plan.write_text(json.dumps(local_plan))
        with self.assertRaisesRegex(ValueError, "finalized receipt path"):
            produce(plan, refused)
        self.assertFalse(refused.exists())

        del local_plan["segments"][0]["receipt"]
        plan.write_text(json.dumps(local_plan))
        local = produce(plan, self.root / "local-package")
        source = local["recordings"][0]
        self.assertEqual(source["sha256"], digest)
        self.assertEqual(source["native"]["fps"], "5/1")
        self.assertEqual(source["comments_sha256"], sha256(sidecar.read_bytes()).hexdigest())
        self.assertTrue({"recording", "started_at", "receipt_sha256"}.isdisjoint(source))
        self.assertEqual([row["kind"] for row in local["assets"]], ["video", "poster", "video_frame"])

        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            return
        from kodi_agent_toolkit.publication import prepare

        publication_plan = self.root / "publication-plan.json"
        publication_plan.write_text(json.dumps({
            "repository": "owner/skin.fixture", "base_revision": "1" * 40,
            "directory": "docs/media", "images": [
                {"file": local["assets"][2]["file"], "description": "Local video frame"}
            ],
        }))
        package = prepare(
            "github", Path(local["manifest"]), publication_plan, self.root / "publish"
        )
        self.assertEqual(package["files"][0]["destination"], "docs/media/" + local["assets"][2]["file"])

    @staticmethod
    def read_band(path: Path, seconds: str) -> bytes:
        data = subprocess.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-ss",
                seconds,
                "-i",
                str(path),
                "-vf",
                "crop=640:80:0:360,format=gray",
                "-frames:v",
                "1",
                "-threads",
                "1",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            timeout=15,
        )
        if len(data) != 640 * 80:
            raise ValueError("Caption sample differs from the expected band")
        return data

    def test_private_output_closes_writer_before_link_and_cleanup(self) -> None:
        destination = self.root / "private.dat"
        unlink = Path.unlink
        link = os.link

        def unlink_closed(path, **kwargs):
            self.assertTrue(writer.closed)
            unlink(path, **kwargs)

        def link_closed(source, target):
            self.assertTrue(writer.closed)
            link(source, target)

        with patch.object(Path, "unlink", autospec=True, side_effect=unlink_closed), patch(
            "kodi_agent_toolkit.video.os.link", side_effect=link_closed
        ):
            with video.private_output(destination) as (writer, staged):
                writer.write(b"complete")
            self.assertFalse(staged.exists())
            self.assertEqual(destination.read_bytes(), b"complete")

            refused = self.root / "refused.dat"
            with self.assertRaisesRegex(ValueError, "refused"):
                with video.private_output(refused) as (writer, staged):
                    writer.write(b"incomplete")
                    raise ValueError("refused")
            self.assertFalse(staged.exists())
            self.assertFalse(refused.exists())

    def test_plan_digest_is_for_the_bounded_parsed_bytes(self) -> None:
        path = self.root / "receipt.json"
        raw = b'{  "state": "ready" }\n'
        path.write_bytes(raw)
        self.assertEqual(video.read_plan_with_digest(path), ({"state": "ready"}, sha256(raw).hexdigest()))
        path.write_bytes(raw + b" " * (64 * 1024))
        with self.assertRaisesRegex(ValueError, "size limit"):
            video.read_plan_with_digest(path)
        with self.assertRaisesRegex(ValueError, "regular local"):
            video.read_plan_with_digest(self.root)

    def test_download_refuses_untrusted_origin_and_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "finalized recording ID"):
            video.download(
                "https://lab.example/mcp",
                Path("unopened"),
                "../secret",
                "b" * 64,
                self.root / "recording.mp4",
            )
        with self.assertRaisesRegex(ValueError, "authorized Kodi Lab HTTPS MCP"):
            video.download(
                "http://lab.example/mcp",
                Path("unopened"),
                "a" * 32,
                "b" * 64,
                self.root / "recording.mp4",
            )
