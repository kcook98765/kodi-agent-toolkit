import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from kodi_agent_toolkit.publication import forum, mock_youtube, prepare


class PublicationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def write(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_forum_draft_final_and_reference_boundaries(self):
        addon = self.root / "addon.xml"
        addon.write_text('<addon id="skin.sample" name="Demo [b]" version="2.0"/>')
        plan = {
            "addon": "skin.sample", "version": "2.0", "repository": "owner/skin.sample",
            "release_status": "beta", "changes": ["Save [draft]"], "limitations": [],
            "kodi_versions": ["Omega 21"], "kodi_lab_credit": True,
            "media": [{"kind": "screenshot", "label": "Home"}],
        }
        draft = self.root / "draft"
        result = forum(addon, self.write("plan", plan), draft, draft=True)
        self.assertEqual(result["unresolved"], 3)
        self.assertIn("Demo &#91;b&#93;", draft.read_text(encoding="utf-8"))
        self.assertIn("Save &#91;draft&#93;", draft.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            forum(addon, self.root / "plan", self.root / "final", draft=False)
        plan["release_url"] = "https://github.com/owner/skin.sample/releases/tag/v2.0"
        plan["installation_url"] = "https://github.com/owner/skin.sample/releases/download/v2.0/skin.sample.zip"
        image = f"https://raw.githubusercontent.com/other/skin.sample/{'1' * 40}/docs/home.png"
        plan["media"][0].update(url=image, approved=True)
        with self.assertRaises(ValueError):
            forum(addon, self.write("plan", plan), self.root / "final", draft=False)
        plan["media"][0]["url"] = image.replace("/other/", "/owner/")
        plan["media"].append(
            {"kind": "youtube", "label": "Demo", "url": "https://www.youtube.com/watch?v=00000000000",
             "approved": True}
        )
        result = forum(addon, self.write("plan", plan), self.root / "final", draft=False)
        self.assertEqual(result["unresolved"], 0)
        self.assertIn("[video=youtube]", (self.root / "final").read_text(encoding="utf-8"))

    def test_forum_refuses_entity_declarations_in_utf16(self):
        addon = self.root / "addon.xml"
        addon.write_bytes(
            '<!DOCTYPE addon [<!ENTITY sample "example">]>'
            '<addon id="skin.sample" name="&sample;" version="2.0"/>'.encode("utf-16")
        )
        with self.assertRaisesRegex(ValueError, "entity declarations"):
            forum(addon, self.root / "unused", self.root / "draft", draft=True)

    def test_github_package_binds_provenance_and_removes_png_metadata(self):
        try:
            from PIL import Image, PngImagePlugin
        except ImportError:
            self.skipTest("optional image dependencies are unavailable")
        path = self.root / "home.png"
        image = Image.new("RGB", (5, 5), "red")
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Comment", "private fixture")
        image.save(path, pnginfo=meta)
        data = path.read_bytes()
        manifest = self.write("media.json", {
            "schema": "kodi-toolkit-media-v1", "addon": "skin.sample", "addon_version": "2.0",
            "assets": [{"file": "home.png", "kind": "native_screenshot", "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest()}],
        })
        plan = self.write("plan.json", {
            "repository": "owner/skin.sample", "base_revision": "1" * 40, "directory": "docs/media",
            "images": [{"file": "home.png", "description": "Home widget"}],
        })
        package = self.root / "export"
        result = prepare("github", manifest, plan, package)
        self.assertEqual(result["files"][0]["destination"], "docs/media/home.png")
        with Image.open(package / "home.png") as derived:
            self.assertNotIn("Comment", derived.info)
        self.assertEqual(path.read_bytes(), data)
        path.write_bytes(data + b"changed")
        with self.assertRaises(ValueError):
            prepare("github", manifest, plan, self.root / "altered")

    def test_mock_reuses_receipt_and_refuses_changed_media_or_destination(self):
        files = []
        for name in ("video.mp4", "thumbnail.png"):
            path = self.root / name
            path.write_bytes(name.encode())
            files.append({"file": name, "bytes": len(name),
                          "sha256": hashlib.sha256(name.encode()).hexdigest()})
        manifest = self.write("publication.json", {
            "schema": "kodi-toolkit-youtube-publication-v1", "channel": "UC" + "1" * 22,
            "visibility": "private", "files": files,
        })
        approval = {"mode": "mock", "channel": "UC" + "1" * 22, "visibility": "private",
                    "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}
        approved = self.write("approval.json", approval)
        receipt = self.root / "receipt.json"
        result = mock_youtube(self.root, approved, receipt)
        self.assertEqual(result, mock_youtube(self.root, approved, receipt))
        with self.assertRaises(ValueError):
            mock_youtube(self.root, self.write("wrong", {**approval, "visibility": "public"}), receipt)
        (self.root / "video.mp4").write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            mock_youtube(self.root, approved, receipt)
