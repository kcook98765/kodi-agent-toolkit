import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kodi_agent_toolkit.managed_media import submit_media
from kodi_agent_toolkit.walkthrough_delivery import deliver
from kodi_agent_toolkit.walkthrough_run import REGISTRY_SCHEMA, explore


class AutonomyTests(unittest.TestCase):
    def test_exploration_replays_only_fixed_controls_and_records_native_observations(self):
        env = {"generation": "omega", "addons": []}
        site = {"environment": env}
        with (
            patch("kodi_agent_toolkit.walkthrough_run.named_target", return_value=site),
            patch("kodi_agent_toolkit.walkthrough_run.assigned_slot") as assigned_slot,
            patch("kodi_agent_toolkit.walkthrough_run.restore_slot"),
            patch("kodi_agent_toolkit.walkthrough_run.verify_live_environment"),
            patch("kodi_agent_toolkit.walkthrough_run.sleep"),
        ):
            slot = assigned_slot.return_value
            gui = slot.__enter__.return_value
            gui.gui.side_effect = [
                {"window": "Home", "focus": "Movies"},
                {"window": "Home", "focus": "Settings"},
                {"window": "Settings", "focus": "Interface"},
            ]
            still = Path("fresh-still.png")
            result = explore(Path("registry.json"), "stock", ["up", "select"], still)
            self.assertEqual([x["focus"] for x in result["actions"]], ["Settings", "Interface"])
            self.assertTrue(result["slot_released"])
            gui.screen.assert_called_once_with(still)
            slot.__exit__.assert_called_once()
            with self.assertRaisesRegex(ValueError, "fixed navigation"):
                explore(Path("registry.json"), "stock", ["RunScript(example)"])

    def test_checked_review_uses_separate_operator_destination_and_original_digest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "take" / "review"
            bundle.mkdir(parents=True)
            registry = root / "sites.json"
            registry.write_text(json.dumps({
                "schema": REGISTRY_SCHEMA,
                "private_review": {"endpoint": "http://localhost:7000/mcp",
                                   "token_file": "review-token", "web_origin": "https://review.test"},
            }), encoding="utf-8")
            receipt = bundle.parent / "receipt.json"
            receipt.write_text(json.dumps({"sha256": "a" * 64}), encoding="utf-8")
            doc = {
                "schema": "kodi-toolkit-walkthrough-v1", "title": "A new procedure",
                "recording": {"sha256": "a" * 64,
                              "receipt_sha256": hashlib.sha256(receipt.read_bytes()).hexdigest()},
                "verification": {"full_decode": "passed", "checkpoint_alignment": "passed"},
                "assets": [{"file": "clean.mp4", "sha256": "a" * 64},
                           {"file": "captioned.mp4", "sha256": "b" * 64}],
            }
            manifest = bundle / "walkthrough.json"
            manifest.write_text(json.dumps(doc), encoding="utf-8")
            with (
                patch("kodi_agent_toolkit.walkthrough_delivery._verify_copy", return_value=[2, 5, 8]),
                patch("kodi_agent_toolkit.walkthrough_delivery.submit_media", return_value={"review_url": "private"}) as post,
            ):
                result = deliver(bundle.parent, registry)
                self.assertEqual(set(result["review"]), {"original", "captioned"})
                self.assertEqual(result["verification"]["seek_ms"]["captioned"], [2, 5, 8])
                self.assertEqual(post.call_args_list[0].args[1:],
                                 ("http://localhost:7000/mcp", root / "review-token"))
                self.assertEqual([c.kwargs["expected_sha256"] for c in post.call_args_list],
                                 ["a" * 64, "b" * 64])
                doc["assets"][0]["sha256"] = "c" * 64
                manifest.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "differs from the original"):
                    deliver(bundle.parent, registry)
                self.assertEqual(post.call_count, 2)

    def test_modified_bytes_fail_before_reading_review_credentials(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "changed.mp4"
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "verified export digest"):
                submit_media(path, "http://localhost/mcp", Path("unavailable-credential"),
                             expected_sha256="0" * 64)
