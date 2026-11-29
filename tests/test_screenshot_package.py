from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from kodi_agent_toolkit.media_production import produce_screenshots
from kodi_agent_toolkit.publication import forum, prepare


@unittest.skipUnless(find_spec("PIL"), "Optional image dependency unavailable")
class ScreenshotPackageTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def write_plan(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def screenshot_plan(self, screenshots, **settings):
        return self.write_plan("screenshots.json", {
            "addon": "skin.example", "addon_name": "Example Skin", "addon_version": "1.2.0",
            "screenshots": screenshots, **settings,
        })

    def make_screenshots(self):
        from PIL import Image, PngImagePlugin

        png = self.root / "local home.png"
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Comment", "private fixture")
        Image.new("RGBA", (100, 50), (50, 100, 150, 125)).save(png, pnginfo=meta)
        jpg = self.root / "settings.jpg"
        image = Image.new("RGB", (50, 100), "blue")
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = "private description"
        image.save(jpg, exif=exif)
        return png, jpg

    def test_local_cli_packages_png_and_jpeg_and_feeds_publication(self):
        from PIL import Image

        png, jpg = self.make_screenshots()
        originals = [path.read_bytes() for path in (png, jpg)]
        captions = ("Home [overview]", "Settings")
        revision = "7" * 40
        plan = self.screenshot_plan([
            {"file": png.name, "caption": captions[0]},
            {"file": str(jpg), "caption": captions[1]},
        ], max_size=[60, 60], source_revision=revision)
        output = self.root / "private review"
        cli = subprocess.run(
            [sys.executable, "-m", "kodi_agent_toolkit.cli", "screenshot-package", str(plan), str(output)],
            capture_output=True, timeout=15,
            env={**os.environ, "PATH": str(self.root)},
        )
        self.assertEqual(cli.returncode, 0, cli.stderr.decode(errors="replace"))
        result = json.loads(cli.stdout)
        media = Path(result.pop("manifest"))
        self.assertEqual(json.loads(media.read_bytes()), result)
        self.assertEqual(result["addon_name"], "Example Skin")
        self.assertEqual(result["source_revision"], revision)
        self.assertEqual({path.name for path in output.iterdir()}, {"media.json", "screen-01.png", "screen-02.png"})
        for asset, raw, caption, image_format in zip(
            result["assets"], originals, captions, ("PNG", "JPEG"), strict=True
        ):
            image_path = output / asset["file"]
            self.assertEqual(asset["kind"], "local_screenshot")
            self.assertEqual(asset["caption"], caption)
            self.assertEqual(asset["source_format"], image_format)
            self.assertEqual(asset["source_sha256"], sha256(raw).hexdigest())
            self.assertEqual(asset["source_bytes"], len(raw))
            self.assertEqual(asset["sha256"], sha256(image_path.read_bytes()).hexdigest())
            self.assertEqual((asset["width"], asset["height"]), (60, 30))
            with Image.open(image_path) as image:
                self.assertEqual(image.size, (60, 30))
                self.assertEqual(dict(image.info), {})
                if image_format == "PNG":
                    self.assertEqual(image.getpixel((0, 0))[3], 125)
        self.assertEqual([path.read_bytes() for path in (png, jpg)], originals)
        self.assertNotIn(png.name, media.read_text(encoding="utf-8"))
        self.assertNotIn(str(jpg), media.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            self.assertEqual(media.stat().st_mode & 0o077, 0)
            self.assertEqual((output / "screen-01.png").stat().st_mode & 0o077, 0)

        github = self.write_plan("github.json", {
            "repository": "owner/skin.example", "base_revision": revision,
            "directory": "docs/media", "images": [{"file": "screen-01.png"}],
        })
        result = prepare("github", media, github, self.root / "github")
        self.assertEqual(result["media_manifest_sha256"], sha256(media.read_bytes()).hexdigest())
        self.assertEqual(result["files"][0]["description"], captions[0])
        self.assertEqual(result["files"][0]["kind"], "local_screenshot")
        with Image.open(self.root / "github" / "screen-01.png") as github_image:
            self.assertEqual(github_image.getpixel((0, 0))[3], 125)
            self.assertEqual(dict(github_image.info), {})

        addon = self.root / "addon.xml"
        addon.write_text('<addon id="skin.example" name="Example Skin" version="1.2.0"/>', encoding="utf-8")
        forum_plan = self.write_plan("forum.json", {
            "addon": "skin.example", "version": "1.2.0", "repository": "owner/skin.example",
            "release_status": "development", "changes": ["Add a settings view"],
            "limitations": [], "kodi_versions": ["Omega 21.3"],
        })
        draft = self.root / "draft.bbcode"
        result = forum(addon, forum_plan, draft, draft=True, media_path=media)
        rendered = draft.read_text(encoding="utf-8")
        self.assertEqual(result["unresolved"], 4)
        self.assertIn("screenshot URL pending · Home &#91;overview&#93;", rendered)
        self.assertNotIn("[img]", rendered)
        self.assertNotIn("captured with", rendered)

        (output / "screen-01.png").write_bytes(b"changed after review")
        with self.assertRaisesRegex(ValueError, "differs from provenance"):
            prepare("github", media, github, self.root / "tampered-github")
        with self.assertRaisesRegex(ValueError, "differs from provenance"):
            forum(addon, forum_plan, self.root / "tampered-draft", draft=True, media_path=media)
        self.assertFalse((self.root / "tampered-github").exists())
        self.assertFalse((self.root / "tampered-draft").exists())

        oversized = self.root / "oversized.json"
        oversized.write_bytes(media.read_bytes() + b" " * (64 * 1024))
        with self.assertRaisesRegex(ValueError, "exceeds 64 KiB"):
            prepare("github", oversized, github, self.root / "oversized-package")
        self.assertFalse((self.root / "oversized-package").exists())

    def test_rejects_invalid_inputs_and_preserves_existing_output(self):
        from PIL import Image, UnidentifiedImageError

        png, _ = self.make_screenshots()
        broken = self.root / "fake.png"
        broken.write_bytes(b"not an image")
        animated = self.root / "animated.png"
        frame = Image.new("RGB", (20, 20), "red")
        frame.save(animated, save_all=True, append_images=[Image.new("RGB", (20, 20), "blue")])
        huge = self.root / "huge.png"
        Image.new("RGB", (4097, 8)).save(huge)
        selection = {"file": png.name, "caption": "Home"}
        new_path = self.root / "new"
        for bad_selection, error in [
            ({"file": broken.name, "caption": "Fake"}, UnidentifiedImageError),
            ({"file": animated.name, "caption": "Animation"}, ValueError),
            ({"file": huge.name, "caption": "Oversized"}, ValueError),
            ({"file": ".", "caption": "Directory"}, ValueError),
            ({"file": png.name, "caption": "Bad\ncaption"}, ValueError),
            ({**selection, "receipt": "claimed.json"}, ValueError),
        ]:
            with self.subTest(bad_selection=bad_selection):
                plan = self.screenshot_plan([selection, bad_selection])
                with self.assertRaises(error):
                    produce_screenshots(plan, new_path)
                self.assertFalse(new_path.exists())

        for settings in ({"max_size": [True, 60]}, {"source_revision": "main"}):
            with self.subTest(settings=settings):
                plan = self.screenshot_plan([selection], **settings)
                with self.assertRaises(ValueError):
                    produce_screenshots(plan, new_path)
                self.assertFalse(new_path.exists())

        plan = self.screenshot_plan([selection])
        result = produce_screenshots(plan, new_path)
        self.assertEqual((result["assets"][0]["width"], result["assets"][0]["height"]), (100, 50))
        saved = Path(result["manifest"]).read_bytes()
        with self.assertRaises(FileExistsError):
            produce_screenshots(plan, new_path)
        self.assertEqual(Path(result["manifest"]).read_bytes(), saved)
