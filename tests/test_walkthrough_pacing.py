import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from kodi_agent_toolkit.walkthrough import _subtitles, _timeline
from kodi_agent_toolkit.walkthrough_mcp import ManagedGui
from kodi_agent_toolkit.walkthrough_pacing import Pacer, resolve, visible_caption
from kodi_agent_toolkit.walkthrough_run import (
    REGISTRY_SCHEMA,
    environments,
    run,
    select,
)


class PacingTests(unittest.TestCase):
    def test_caption_is_anchored_before_native_activation(self):
        state = {"window": "Select dialog", "focus": "Settings"}
        step = {"id": "settings", "before": state, "expect": state, "pause": "selection",
                "caption": "Select Settings."}
        timeline = []
        pacer = Pacer(resolve({"preset": "standard"}), "anchor",
                      wait=lambda length: timeline.append(("wait", length)))
        with patch("kodi_agent_toolkit.walkthrough.timestamp", side_effect=[2000, 3800]):
            event = pacer.show(step, lambda: state, lambda: timeline.append(("activate", None)))
        self.assertEqual(timeline, [("wait", 1.8), ("activate", None)])
        self.assertEqual((event["ms"], event["activation_ms"]), (2000, 3800))
        event["before_observed"] = state
        binding = {"recording": "a", "started_at": "clock", "generation": "omega", "incarnation": "i"}
        rows = _timeline({"pacing": {}, "steps": [step]}, {**binding, "events": [event]}, binding, 8000)
        self.assertIn("00:00:02,000", _subtitles(rows, 8000))
        event["activation_ms"] = 3100
        with self.assertRaisesRegex(ValueError, "earlier"):
            _timeline({"pacing": {}, "steps": [step]}, {**binding, "events": [event]}, binding, 8000)

    def test_keyboard_waits_for_render_and_refuses_focus_drift(self):
        state = {"window": "Virtual keyboard"}
        step = {"id": "text", "expect": state, "pause": "keyboard-entry"}
        pause = Mock()
        send = Mock()
        observe = Mock(side_effect=[state, state, {"window": "Home"}])
        with self.assertRaisesRegex(ValueError, "focus changed"):
            Pacer(resolve(), wait=pause).show(step, observe, send)
        self.assertEqual([call.args[0] for call in pause.call_args_list], [.85, 1.75])
        send.assert_not_called()

    def test_preset_limits_and_caption_detail(self):
        self.assertEqual(resolve({"preset": "beginner", "selection_ms": 1900}).selection_ms, 1900)
        step = {"caption": "A more detailed step.", "caption_detail": "detailed"}
        self.assertIsNone(visible_caption(step, resolve({"preset": "concise"})))
        self.assertEqual(visible_caption(step, resolve({"preset": "beginner"})), step["caption"])
        with self.assertRaises(ValueError):
            resolve({"navigation_ms": -1})

    def test_registry_requires_exact_isolated_identity_and_omits_secrets(self):
        env = {"generation": "omega", "kodi_version": "21.3", "runtime": "omega",
               "library": "empty", "skin": {"id": "skin.estuary", "version": "4"},
               "addons": []}
        target = {"name": "stock", "isolated": True, "baseline": "clean",
                  "endpoint": "http://localhost/mcp", "token_file": "private", "environment": env}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.json"
            path.write_text(json.dumps({"schema": REGISTRY_SCHEMA, "targets": [target]}))
            self.assertEqual(environments(path), [{"name": "stock", "environment": env}])
            self.assertEqual(select(path, env), target)
            with self.assertRaisesRegex(ValueError, "Exactly one"):
                select(path, {**env, "runtime": "different"})

    def test_snapshot_name_is_forwarded_as_an_argument(self):
        gui = ManagedGui.__new__(ManagedGui)
        with patch.object(gui, "_rpc", return_value={"content": [{"text": '{"result":{}}'}]}) as rpc:
            gui._call("managed_snapshot_load", generation="omega", name="clean")
        rpc.assert_called_once_with(
            "tools/call", {"name": "managed_snapshot_load",
                           "arguments": {"generation": "omega", "name": "clean"}},
        )

    def test_failed_rehearsal_stops_only_the_claimed_site_and_releases(self):
        registry = Path("registry")
        target = {"name": "fixture", "baseline": "stock", "endpoint": "http://localhost/mcp",
                  "token_file": "private"}
        plan = {"environment": {"generation": "omega"}, "start": {"window": "Home"},
                "steps": [{"actions": []}]}
        with (
            TemporaryDirectory() as tmp,
            patch("kodi_agent_toolkit.walkthrough_run.video.read_plan", return_value=plan),
            patch("kodi_agent_toolkit.walkthrough_run.validate", return_value=plan),
            patch("kodi_agent_toolkit.walkthrough_run.select", return_value=target),
            patch("kodi_agent_toolkit.walkthrough_run.require_capacity"),
            patch("kodi_agent_toolkit.walkthrough_run.verify_environment"),
            patch("kodi_agent_toolkit.walkthrough_run.ManagedGui") as adapter,
            patch("kodi_agent_toolkit.walkthrough_run.replay", side_effect=ValueError("wrong GUI")),
            patch("kodi_agent_toolkit.walkthrough_run.capture_replay") as capture,
        ):
            root = Path(tmp)
            adapter.return_value.gui.return_value = plan["start"]
            call = adapter.return_value._call
            responses = {"managed_status": {"state": "stopped", "owner": None},
                         "managed_snapshot_list": {"snapshots": [{"name": "stock"}]}}
            call.side_effect = lambda tool, **kwargs: responses.get(tool, {})
            with self.assertRaisesRegex(ValueError, "wrong GUI"):
                run(root / "plan", root / registry, root / "out", "hd-demonstration", 60)
            calls = [item.args[0] for item in call.call_args_list]
            self.assertEqual(calls[-2:], ["managed_stop", "managed_release"])
            self.assertFalse([p for p in root.iterdir() if p.suffix != ".lock"])
            capture.assert_not_called()
