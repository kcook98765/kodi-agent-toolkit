import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from kodi_agent_toolkit.walkthrough_install import install
from kodi_agent_toolkit.walkthrough_run import REGISTRY_SCHEMA

SOURCE = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == "linux", "Dedicated installer requires Linux")
class WalkthroughUpgradeTests(unittest.TestCase):
    def test_replace_preserves_project_content_protected_names_and_previous_installation(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            registry = root / "sites.json"
            registry.write_text(json.dumps({"schema": REGISTRY_SCHEMA, "targets": []}))
            registry.chmod(0o600)
            project = root / "project"
            first = install(project, registry, SOURCE)
            config = project / "opencode.json"
            guide = project / "TOOLKIT-GUIDE.md"
            storyboard = project / "approved.json"
            storyboard.write_text("original storyboard\n")
            inode = project.stat().st_ino
            previous_guide = guide.read_bytes()
            current = json.loads(config.read_bytes())
            protected = project.relative_to(project.anchor).as_posix() + "/approved.json"
            current["agent"]["Kodi Walkthrough"]["permission"]["edit"][protected] = "deny"
            config.write_text(json.dumps(current))
            original = config.read_bytes()

            new = install(project, registry, SOURCE, replace=True)
            self.assertEqual(project.stat().st_ino, inode)
            self.assertEqual(storyboard.read_text(), "original storyboard\n")
            self.assertEqual((Path(new["previous_install"]) / config.name).read_bytes(), original)
            self.assertEqual((Path(new["previous_install"]) / guide.name).read_bytes(), previous_guide)
            effective = json.loads(config.read_bytes())
            self.assertEqual(effective["agent"]["Kodi Walkthrough"]["permission"]["edit"][protected], "deny")
            self.assertNotEqual(first["launcher"], new["launcher"])
            self.assertIn(new["launcher"] + " start *",
                          effective["agent"]["Kodi Walkthrough"]["permission"]["bash"])

    def test_replace_refuses_mixed_project_settings(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            registry = root / "sites.json"
            registry.write_text(json.dumps({"schema": REGISTRY_SCHEMA, "targets": []}))
            registry.chmod(0o600)
            project = root / "project"
            install(project, registry, SOURCE)
            config = project / "opencode.json"
            current = json.loads(config.read_bytes())
            current["agent"]["ordinary-development"] = {"mode": "primary"}
            config.write_text(json.dumps(current))
            with self.assertRaisesRegex(ValueError, "additional OpenCode settings"):
                install(project, registry, SOURCE, replace=True)
            self.assertEqual(json.loads(config.read_bytes()), current)
