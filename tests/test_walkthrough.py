import hashlib
import json
import os
from zipfile import ZipFile
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from kodi_agent_toolkit import video, walkthrough, walkthrough_archive, walkthrough_bundle
from kodi_agent_toolkit.walkthrough_mcp import (
    capture_replay,
    replay_mcp,
    verify_environment,
)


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

    def test_capture_stops_the_exact_take_after_a_divergent_gui(self):
        plan = sample()
        for step in plan["steps"]:
            step["actions"] = ["up"]
        active = {"state": "recording", "recording": "a" * 32, "generation": "omega",
                  "incarnation": "b" * 64, "started_at": "2026-12-01T12:00:00+00:00"}
        final = {**active, "state": "ready"}
        with (
            TemporaryDirectory() as tmp,
            patch("kodi_agent_toolkit.walkthrough_mcp.verify_environment"),
            patch("kodi_agent_toolkit.walkthrough_mcp.ManagedGui") as gui,
            patch("kodi_agent_toolkit.walkthrough_mcp.replay", side_effect=ValueError("GUI changed")),
            patch.object(video, "download") as download,
        ):
            root = Path(tmp)
            manifest, out = root / "plan.json", root / "take"
            manifest.write_text(json.dumps(plan))
            mock = gui.return_value
            mock.gui.return_value = plan["start"]
            mock._call.side_effect = [{"recording": active["recording"]}, {}]
            mock.recording_status.side_effect = [active, final]
            with self.assertRaisesRegex(ValueError, "GUI changed"):
                capture_replay(manifest, "http://127.0.0.1/mcp", root / "token",
                               out, "hd-demonstration", 30)
            mock._call.assert_called_with("managed_recording_stop", recording=active["recording"])
            mock.connection.close.assert_called_once_with()
            download.assert_not_called()
            self.assertEqual(video.read_plan(out / "receipt.json"), final)

    def test_recorder_expiring_during_the_replay_leaves_no_complete_timeline(self):
        plan = sample()
        for step in plan["steps"]:
            step["actions"] = []
        active = {"state": "recording", "recording": "a" * 32, "generation": "omega",
                  "incarnation": "b" * 64, "started_at": "2026-12-01T12:00:00+00:00"}
        final = {**active, "state": "ready"}
        with (
            TemporaryDirectory() as tmp,
            patch("kodi_agent_toolkit.walkthrough_mcp.verify_environment"),
            patch("kodi_agent_toolkit.walkthrough_mcp.ManagedGui") as gui,
            patch("kodi_agent_toolkit.walkthrough_mcp.replay"),
        ):
            root = Path(tmp)
            manifest, out = root / "plan.json", root / "take"
            manifest.write_text(json.dumps(plan))
            mock = gui.return_value
            mock.gui.return_value = plan["start"]
            mock._call.return_value = active
            mock.recording_status.side_effect = [active, final]
            with self.assertRaisesRegex(ValueError, "recorder stopped"):
                capture_replay(manifest, "http://127.0.0.1/mcp", root / "token",
                               out, "hd-demonstration", 30)
            mock._call.assert_called_once_with("managed_recording_start", generation="omega",
                                               preset="hd-demonstration", seconds="30")
            self.assertFalse((out / "events.json").exists())
            self.assertEqual(video.read_plan(out / "receipt.json"), final)

    def test_verify_environment_checks_native_versions_and_mounted_pack(self):
        plan = sample()
        plan["environment"]["skin"]["version"] = "4.0.0"
        plan["environment"]["library_pack"] = "small-1"
        status = {"generation": "omega", "state": "ready", "bridge": {"kodi_version": "21.3"},
                  "sample_library": {"pack": "small-1", "state": "mounted"}}
        inventory = [{"addonid": "skin.estuary", "enabled": True, "version": "4.0.0"}]
        with TemporaryDirectory() as tmp, patch("kodi_agent_toolkit.walkthrough_mcp.ManagedGui") as gui:
            root = Path(tmp)
            manifest = root / "plan.json"
            manifest.write_text(json.dumps(plan))
            gui.return_value.gui.return_value = {"skin": "skin.estuary"}
            gui.return_value._call.side_effect = [status, inventory]
            result = verify_environment(manifest, "http://127.0.0.1/mcp", root / "token")
            self.assertEqual(result["sample_pack"], "small-1")
            inventory[0]["version"] = "3.0.5"
            gui.return_value._call.side_effect = [status, inventory]
            with self.assertRaisesRegex(ValueError, "exact enabled version"):
                verify_environment(manifest, "http://127.0.0.1/mcp", root / "token")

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
            paths = [root / name for name in ("resolved-plan.json", "events.json", "receipt.json")]
            for path, data in zip(paths, [plan, {**capture, "events": [
                {"id": "settings", "ms": 1200, "observed": {"window": "Settings"}}
            ]}, capture], strict=True):
                path.write_text(json.dumps(data))
            output = root / "review"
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

            portable = root / "portable.zip"
            # Local delivery receipts remain outside a portable export.
            (root / "private-review.json").write_text('{"endpoint":"private-site"}')
            (root / "start.json").write_text(json.dumps(capture))
            (root / "checkpoints.jsonl").write_text("{}\n")
            index = walkthrough_bundle.save(root, portable, require_complete=True)
            self.assertEqual(index["native_sha256"], digest)
            with ZipFile(portable) as package:
                names = set(package.namelist())
                self.assertNotIn("review/clean.mp4", names)
                self.assertFalse(names & {"private-review.json", "start.json", "checkpoints.jsonl"})
                self.assertTrue(walkthrough_bundle.MEDIA <= names)
                self.assertEqual(package.read("original.mp4"), original.read_bytes())
            destination = root / "imported"
            walkthrough_bundle.load(portable, destination, require_complete=True)
            self.assertEqual(original.read_bytes(), (destination / "original.mp4").read_bytes())
            (root / "private-review.json").unlink()
            walkthrough_bundle.save(root, root / "metadata.zip")
            with self.assertRaisesRegex(ValueError, "requires the original"):
                walkthrough_bundle.load(root / "metadata.zip", root / "incomplete", require_complete=True)
            if os.name == "posix":
                archive = root / "archive"
                archive.mkdir()
                subdirectory = archive / "walkthroughs"
                subdirectory.mkdir()
                subdirectory.chmod(0o777)
                status_directory = root / "archive-status"
                status_directory.mkdir()

                def location(path):
                    info = path.stat()
                    return info.st_dev, info.st_ino

                settings = {"host_path": str(archive), "root": location(archive),
                            "status": location(status_directory),
                            "directories": {"walkthroughs": location(subdirectory)},
                            "automatic": ["walkthroughs"]}
                site = root / "compose.media-archive.json"
                site.write_text(json.dumps({"services": {"web": {
                    "environment": {"KODI_LAB_MEDIA_ARCHIVE": json.dumps(settings)},
                    "volumes": [{"source": str(archive)}],
                }}}))
                registry = root / "registry.json"
                registry.write_text(json.dumps({"media_archive_site": str(site)}))
                other = root / "other-take"
                other.mkdir()
                for name in ("original.mp4", "resolved-plan.json", "receipt.json", "events.json"):
                    shutil.copyfile(root / name, other / name)
                shutil.copytree(output, other / "review")
                approvals = root / "approvals"
                approvals.mkdir(mode=0o755)
                incomplete = {"state": "partial"}
                complete = {"state": "complete"}
                required = {"state": "approval_required"}
                with patch.multiple(walkthrough_archive, APPROVALS=approvals, APPROVAL_UID=os.geteuid()):
                    self.assertEqual(walkthrough_archive.publish_if_configured(root, registry, incomplete), incomplete)
                    self.assertEqual(walkthrough_archive.publish_if_configured(root, registry, complete)["archive"],
                                     required)
                    identity = walkthrough_archive.approval_identity(root, registry)
                    approval = Path(identity["approval_file"])
                    approval.write_text(identity["package_sha256"] + "\n")
                    approval.chmod(0o644)
                    self.assertEqual(walkthrough_archive.approval_identity(other, registry)["package_sha256"],
                                     identity["package_sha256"])
                    self.assertEqual(walkthrough_archive.publish_if_configured(other, registry, complete)["archive"],
                                     required)
                    self.assertFalse(list(subdirectory.iterdir()))

                    approval.chmod(0o666)
                    self.assertEqual(walkthrough_archive.publish_if_configured(root, registry, complete)["archive"]["state"],
                                     "failed")
                    approval.chmod(0o644)
                    request = root / "request.txt"
                    request.write_text("Altered public package companion")
                    changed = walkthrough_archive.publish_if_configured(root, registry, complete)["archive"]
                    self.assertIn("Owner approval does not match", changed["message"])
                    request.unlink()
                    self.assertFalse(list(subdirectory.iterdir()))

                    unavailable = archive / "unavailable"
                    subdirectory.rename(unavailable)
                    failure = walkthrough_archive.publish_if_configured(root, registry, complete)
                    self.assertEqual(failure["state"], "complete")
                    self.assertEqual(failure["archive"]["state"], "failed")
                    self.assertEqual(original.read_bytes(), (root / "original.mp4").read_bytes())
                    unavailable.rename(subdirectory)
                    with patch.object(walkthrough_archive.os, "link", side_effect=OSError("interrupted export")):
                        failure = walkthrough_archive.publish_if_configured(root, registry, complete)
                    self.assertEqual(failure["archive"]["state"], "failed")
                    self.assertFalse(list(subdirectory.iterdir()))
                    self.assertEqual(original.read_bytes(), (root / "original.mp4").read_bytes())
                    result = walkthrough_archive.retry(root, registry)
                    self.assertEqual(result["state"], "published")
                    with self.assertRaisesRegex(ValueError, "already has"):
                        walkthrough_archive.retry(root, registry)
                    self.assertEqual(walkthrough_archive.publish_if_configured(other, registry, complete)["archive"],
                                     required)
                published = subdirectory / result["filename"]
                first = published.read_bytes()
                self.assertEqual((status_directory / "walkthrough.txt").read_text(), "archive_destination_exists\n")
                with self.assertRaisesRegex(ValueError, "already has"):
                    walkthrough_archive.publish(root, site)
                self.assertEqual(first, published.read_bytes())
                destination = root / "from-site"
                walkthrough_bundle.load(published, destination, require_complete=True)
                self.assertEqual(original.read_bytes(), (destination / "original.mp4").read_bytes())
                subdirectory.rename(archive / "moved-by-user")
                subdirectory.mkdir()
                with self.assertRaisesRegex(ValueError, "directory changed"):
                    walkthrough_archive.publish(root, site)
                self.assertEqual(first, (archive / "moved-by-user" / published.name).read_bytes())
            (output / "result.png").unlink()
            with self.assertRaisesRegex(ValueError, "requires the original"):
                walkthrough_bundle.save(root, root / "bad.zip", require_complete=True)
            self.assertFalse((root / "bad.zip").exists())
