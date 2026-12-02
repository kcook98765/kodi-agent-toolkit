import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from kodi_agent_toolkit import walkthrough_bundle as bundle
from kodi_agent_toolkit.walkthrough import recording_settings, validate
from test_walkthrough import sample


class WalkthroughBundleTests(unittest.TestCase):
    def test_metadata_roundtrip_retains_request_and_previous_revision(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan = sample()
            request = "Show these settings.\nKeep the recorded walkthrough private."
            plan["original_request"] = request
            plan["recording_settings"] = {"preset": "demonstration", "seconds": 45}
            storyboard = root / "storyboard.json"
            storyboard.write_text(json.dumps(plan))
            archive = root / "first.zip"
            first = bundle.save(storyboard, archive)
            loaded = root / "unrelated" / "portability"
            loaded.parent.mkdir()
            self.assertEqual(bundle.load(archive, loaded), first)
            self.assertEqual((loaded / "request.txt").read_text(), request)
            self.assertEqual(json.loads((loaded / bundle.PLAN).read_bytes()), plan)
            self.assertIsNone(first["native_sha256"])
            self.assertFalse((loaded / "original.mp4").exists())
            before = archive.read_bytes()
            prior = loaded / bundle.PLAN
            plan["pacing"] = {"preset": "beginner"}
            storyboard.write_text(json.dumps(plan))
            revision = bundle.save(storyboard, root / "second.zip", previous=prior)
            self.assertEqual(revision["previous_storyboard_sha256"], first["storyboard_sha256"])
            self.assertNotEqual(revision["storyboard_sha256"], first["storyboard_sha256"])
            self.assertEqual(archive.read_bytes(), before)
            with self.assertRaisesRegex(ValueError, "unused"):
                bundle.save(storyboard, archive)

    def test_load_refuses_archive_paths_and_corruption(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan = root / "storyboard.json"
            plan.write_text(json.dumps(sample()))
            archive = root / "source.zip"
            bundle.save(plan, archive)
            for file, expected in (("../outside.txt", "archive paths"),
                                   (bundle.PLAN, "checksum")):
                broken = root / ("traversal.zip" if file.startswith(".") else "edited.zip")
                with ZipFile(archive) as source, ZipFile(broken, "w") as out:
                    for name in source.namelist():
                        out.writestr(name, b"{}" if name == file else source.read(name))
                    if file.startswith("."):
                        out.writestr(file, b"fixture")
                with self.assertRaisesRegex(ValueError, expected):
                    bundle.load(broken, root / "destination")
                self.assertFalse((root / "outside.txt").exists())
                self.assertFalse((root / "destination").exists())

    def test_bundle_rejects_connection_settings_and_unverified_media(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan = sample()
            storyboard = root / "storyboard.json"
            plan["environment"]["token_file"] = "operator-file"
            storyboard.write_text(json.dumps(plan))
            archive = root / "bad.zip"
            with self.assertRaisesRegex(ValueError, "private connection"):
                bundle.save(storyboard, archive)
            plan["environment"].pop("token_file")
            storyboard.write_text(json.dumps(plan))
            with self.assertRaisesRegex(ValueError, "No verified native original"):
                bundle.save(storyboard, archive, include_video=True)
            self.assertFalse(archive.exists())

    def test_load_rejects_private_index_fields_and_unbound_review_assets(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            plan = root / "storyboard.json"
            plan.write_text(json.dumps(sample()))
            archive = root / "source.zip"
            index = bundle.save(plan, archive)
            variants = [({"endpoint": "private-site"}, "private connection"),
                        ({"other": True}, "inventory"),
                        ({"media_review_assets": {"original": {"id": "a" * 32, "sha256": "b" * 64}}},
                         "complete verified review")]
            for number, (extra, message) in enumerate(variants):
                changed = root / f"changed-{number}.zip"
                with ZipFile(archive) as source, ZipFile(changed, "w") as out:
                    for name in source.namelist():
                        out.writestr(name, json.dumps(index | extra) if name == "bundle.json" else source.read(name))
                with self.assertRaisesRegex(ValueError, message):
                    bundle.load(changed, root / "destination")
                self.assertFalse((root / "destination").exists())

    def test_caption_changes_preserve_the_execution_identity(self):
        plan = sample()
        edited = json.loads(json.dumps(plan))
        edited["steps"][0]["caption"] = "New caption"
        edited["steps"][0]["chapter"] = "New chapter"
        edited["steps"][0]["instruction"] = "Clarified instruction"
        self.assertEqual(bundle._execution(plan), bundle._execution(edited))
        edited["steps"][0]["hold_ms"] = 1500
        self.assertNotEqual(bundle._execution(plan), bundle._execution(edited))

    def test_recording_budget_is_checked_and_explicit_override_is_supported(self):
        plan = sample()
        plan["recording_settings"] = {"preset": "demonstration", "seconds": 700}
        validate(plan)
        self.assertEqual(recording_settings(plan, seconds=55),
                         {"preset": "demonstration", "seconds": 55})
        with self.assertRaisesRegex(ValueError, "recording preset"):
            recording_settings(plan, preset="hd-demonstration")
