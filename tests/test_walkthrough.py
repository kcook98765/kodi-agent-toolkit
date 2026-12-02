import hashlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from kodi_agent_toolkit import video, walkthrough
from kodi_agent_toolkit.walkthrough_mcp import replay_mcp


def sample():
    path = Path(__file__).resolve().parents[1] / "examples/walkthrough/estuary-settings.json"
    return json.loads(path.read_bytes())


class WalkthroughTest(unittest.TestCase):
    def test_bad_environment_and_duplicate_steps_are_refused(self):
        plan = sample()
        plan["environment"]["mode"] = "saved"
        with self.assertRaisesRegex(ValueError, "saved baseline"):
            walkthrough.validate(plan)
        plan["environment"]["baseline"] = "test-baseline"
        plan["steps"].append(plan["steps"][0])
        with self.assertRaisesRegex(ValueError, "unique"):
            walkthrough.validate(plan)

    def test_replay_never_dispatches_after_divergence(self):
        plan = sample()
        plan["steps"][0]["actions"] = ["up"]
        plan["steps"][1]["actions"] = ["select"]
        observe = Mock(side_effect=[plan["start"], {"window": "wrong"}])
        navigate = Mock()
        with (
            patch.object(walkthrough, "monotonic", side_effect=[10, 14]),
            patch.object(walkthrough, "sleep"),
            self.assertRaisesRegex(ValueError, "checkpoint failed"),
        ):
            walkthrough.replay(plan, observe, navigate)
        navigate.assert_called_once_with("up")

    def test_capture_replay_writes_real_observations_in_order(self):
        plan = sample()
        plan["steps"][0]["actions"] = ["up"]
        plan["steps"][1]["actions"] = ["select"]
        with TemporaryDirectory() as tmp, patch("kodi_agent_toolkit.walkthrough_mcp.ManagedGui") as gui,                 patch.object(walkthrough, "sleep"), patch.object(walkthrough, "timestamp", side_effect=[1100, 8000]):
            root = Path(tmp)
            manifest, receipt, events = (root / name for name in ("plan.json", "active.json", "events.json"))
            manifest.write_text(json.dumps(plan))
            capture = {"state": "recording", "recording": "a" * 32, "generation": "omega",
                       "incarnation": "b" * 64, "started_at": "2026-12-01T12:00:00+00:00"}
            receipt.write_text(json.dumps(capture))
            gui.return_value.recording_status.return_value = capture
            gui.return_value.gui.side_effect = [plan["start"], *(step["expect"] for step in plan["steps"])]
            result = replay_mcp(manifest, "http://127.0.0.1/mcp", root / "token",
                                receipt=receipt, events=events)
            self.assertEqual(result["steps"], 2)
            log = video.read_plan(events)
            self.assertEqual([row["ms"] for row in log["events"]], [1100, 8000])
            self.assertEqual(log["events"][1]["observed"]["focus"], "System")
            with self.assertRaisesRegex(ValueError, "unused"):
                replay_mcp(manifest, "http://127.0.0.1/mcp", root / "token",
                           receipt=receipt, events=events)

    def test_event_timeline_cannot_be_reused_for_an_unrelated_take(self):
        plan = sample()
        receipt = {"recording": "a" * 32, "generation": "omega", "incarnation": "b" * 64, "started_at": "2026-12-01T12:00:00+00:00"}
        rows = [{"id": step["id"], "ms": i * 5000, "observed": step["expect"]}
                for i, step in enumerate(plan["steps"])]
        log = {**receipt, "events": rows}
        timeline = walkthrough._timeline(plan, log, receipt, 9000)
        self.assertIn("00:00:05.000 --> 00:00:09.000", walkthrough._subtitles(timeline, 9000, vtt=True))
        for changed in ({**log, "recording": "b" * 32}, {**log, "events": rows[::-1]}):
            with self.assertRaises(ValueError):
                walkthrough._timeline(plan, changed, receipt, 9000)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_render_continuous_clean_and_captioned_without_editing_source(self):
        filters = subprocess.check_output(["ffmpeg", "-hide_banner", "-filters"], text=True)
        if " subtitles " not in filters:
            self.skipTest("requires libass")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "original.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=size=640x360:rate=5:duration=5", "-pix_fmt", "yuv420p",
                            "-c:v", "libx264", str(original)], check=True)
            digest = hashlib.sha256(original.read_bytes()).hexdigest()
            capture = {"recording": "a" * 32, "generation": "omega", "incarnation": "b" * 64, "started_at": "2026-12-01T12:00:00+00:00",
                       "state": "ready", "sha256": digest, "duration_seconds": 5, "fps": 5,
                       "width": 640, "height": 360, "bytes": original.stat().st_size}
            plan = sample()
            plan["steps"][0]["caption_ms"] = 1500
            plan["steps"] = plan["steps"][:1]
            paths = [root / name for name in ("manifest.json", "events.json", "ready.json")]
            for path, data in zip(paths, [plan, {**capture, "events": [
                {"id": "settings", "ms": 1200, "observed": {"window": "Settings"}}
            ]}, capture], strict=True):
                path.write_text(json.dumps(data))
            output = root / "out"
            result = walkthrough.render(*paths, original, output)
            self.assertEqual(original.read_bytes(), (output / "clean.mp4").read_bytes())
            self.assertEqual(result["captioned"]["height"], 424)
            self.assertEqual(result["captioned"]["duration"], 5)
            self.assertIn("00:00:01,200 --> 00:00:02,700", (output / "captions.srt").read_text())
            frame = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", "1.5",
                                             "-i", str(output / "captioned.mp4"),
                                             "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
            self.assertLess(max(frame[:640 * 360]), 50)
            self.assertGreater(max(frame[640 * 360:]), 180)
            self.assertTrue((output / "result.png").is_file())
            self.assertEqual(result["verification"]["visual_and_playback_review"], "pending")
