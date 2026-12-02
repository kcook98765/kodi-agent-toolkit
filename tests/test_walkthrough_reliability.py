import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from kodi_agent_toolkit import walkthrough_jobs as jobs
from kodi_agent_toolkit.walkthrough import _timeline
from kodi_agent_toolkit.walkthrough_delivery import _previous_original, deliver
from kodi_agent_toolkit.walkthrough_install import edit_rules
from kodi_agent_toolkit.walkthrough_mcp import collect_capture


class ReliabilityTests(unittest.TestCase):
    def test_rules_use_project_path_relative_to_worktree(self):
        root = Path.cwd().anchor
        project = Path(root) / "alternate" / "home" / "Walkthrough"
        rules = edit_rules(project, Path(root))
        allow = "alternate/home/Walkthrough/*.json"
        self.assertEqual(rules[allow], "allow")
        self.assertGreater(list(rules).index("alternate/home/Walkthrough/*/*"), list(rules).index(allow))
        self.assertEqual(rules["alternate/home/Walkthrough/opencode.json"], "deny")
        self.assertEqual(edit_rules(project, project)["*.json"], "allow")

    def test_a_disconnected_caller_sees_an_interrupted_worker(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            registry = root / "sites.json"
            identifier = "a" * 32
            job = jobs._root(project, registry) / identifier
            job.mkdir(parents=True)
            jobs._write(job / "status.json", {"state": "running", "stage": "recording"})
            with patch.object(jobs, "_active", return_value=False):
                result = jobs.status(project, registry, identifier)
            self.assertEqual(result["state"], "interrupted")
            self.assertEqual(result["stage"], "recording")
            with self.assertRaisesRegex(ValueError, "assigned project"):
                jobs.status(root / "unrelated", registry, identifier)

    def test_partial_capture_without_complete_timeline_never_renders(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "original.mp4"
            original.write_bytes(b"already verified transfer fixture")
            binding = {"recording": "a" * 32, "incarnation": "b" * 64, "generation": "omega"}
            receipt = {**binding, "state": "ready", "started_at": "2026-01-01T00:00:00+00:00",
                       "sha256": hashlib.sha256(original.read_bytes()).hexdigest()}
            (root / "start.json").write_text(json.dumps(binding))
            (root / "receipt.json").write_text(json.dumps(receipt))
            (root / "resolved-plan.json").write_text(json.dumps({"environment": {"generation": "omega"}}))
            (root / "checkpoints.jsonl").write_text(json.dumps({"id": "first", "ms": 1200}) + "\n")
            with (patch("kodi_agent_toolkit.walkthrough_mcp.validate", side_effect=lambda plan: plan),
                  patch("kodi_agent_toolkit.walkthrough_mcp.video.download") as download,
                  patch("kodi_agent_toolkit.walkthrough.render") as render):
                result = collect_capture(root, "http://127.0.0.1/mcp", root / "token")
            self.assertEqual(result["state"], "partial")
            self.assertFalse((root / "review").exists())
            download.assert_not_called()
            render.assert_not_called()

    def test_observed_outcome_after_recording_end_is_not_complete(self):
        receipt = {"recording": "a", "incarnation": "b", "generation": "omega",
                   "started_at": "2026-01-01T00:00:00+00:00"}
        plan = {"steps": [{"id": "one", "expect": {"window": "Home"}}]}
        event = {"id": "one", "ms": 500, "observed": {"window": "Home"}, "verified_ms": 1001}
        with self.assertRaisesRegex(ValueError, "observed outcome"):
            _timeline(plan, dict(receipt, events=[event]), receipt, 1000)

    def test_an_ambiguous_second_upload_never_resubmits_either_variant(self):
        from kodi_agent_toolkit.walkthrough import SCHEMA
        from kodi_agent_toolkit.walkthrough_run import REGISTRY_SCHEMA

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            review = root / "review"
            review.mkdir()
            registry = root / "sites.json"
            registry.write_text(json.dumps({"schema": REGISTRY_SCHEMA, "private_review": {
                "endpoint": "http://127.0.0.1/mcp", "web_origin": "http://127.0.0.1", "token_file": "token"
            }}))
            digest = "a" * 64
            receipt = root / "receipt.json"
            receipt.write_text(json.dumps({"sha256": digest}))
            (review / "walkthrough.json").write_text(json.dumps({
                "schema": SCHEMA, "title": "Review fixture",
                "recording": {"sha256": digest, "receipt_sha256": hashlib.sha256(receipt.read_bytes()).hexdigest()},
                "verification": {"full_decode": "passed", "checkpoint_alignment": "passed"},
                "assets": [{"file": "clean.mp4", "sha256": digest}, {"file": "captioned.mp4", "sha256": "b" * 64}],
            }))
            with (patch("kodi_agent_toolkit.walkthrough_delivery._verify_issuer"),
                  patch("kodi_agent_toolkit.walkthrough_delivery._verify_copy"),
                  patch("kodi_agent_toolkit.walkthrough_delivery.submit_media",
                        side_effect=[{"id": "known"}, TimeoutError("no reply")]) as upload):
                with self.assertRaises(TimeoutError):
                    deliver(root, registry)
                with self.assertRaisesRegex(ValueError, "upload outcome is unknown"):
                    deliver(root, registry)
                self.assertEqual(upload.call_count, 2)
            self.assertTrue((root / ".delivery-original.json").is_file())
            self.assertFalse((root / "private-review.json").exists())

    def test_revision_reuses_the_original_only_from_the_same_private_recipient(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            identity = {"capture_receipt_sha256": "a" * 64, "destination": "https://review.example/mcp",
                        "web_origin": "https://review.example"}
            digest = "b" * 64
            link = {"id": "c" * 32, "sha256": digest, "review_url": f"https://review.example/media-review/{'c' * 32}"}
            original = root / ".previous-original-review.json"
            original.write_text(json.dumps({**identity, "review": {"original": link}}))
            self.assertEqual(_previous_original(root, identity, digest), link)
            self.assertIsNone(_previous_original(root, {**identity, "destination": "https://elsewhere.example/mcp"}, digest))
            self.assertIsNone(_previous_original(root, identity, "d" * 64))

    @unittest.skipUnless(shutil.which("node"), "Node is required to check the OpenCode editor guard")
    def test_editor_guard_rejects_move_link_config_and_external_files(self):
        with TemporaryDirectory() as tmp:
            project = Path(tmp)
            guard = Path(__file__).resolve().parents[1] / "src/kodi_agent_toolkit/walkthrough_editor.mjs"
            owned = project / "owned.json"
            owned.write_text("{}\n")
            os.link(owned, project / "hard.json")
            subprocess.run(["node", "--input-type=module", "-e", r"""
                import assert from 'node:assert/strict'
                const guard = (await import(process.argv[1])).default
                const hooks = await guard({directory: process.argv[2]})
                await hooks['chat.message']({sessionID:'s', agent:'Kodi Walkthrough'})
                const edit = async part => hooks['tool.execute.before']({sessionID:'s',tool:'apply_patch'},
                    {args:{patchText:'*** Begin Patch\n' + part + '\n*** End Patch'}})
                await edit('*** Add File: new.json\n+{}')
                await edit('*** Add File: captions.vtt\n+WEBVTT')
                const denied = ['opencode.json', 'code.py', 'outside/child.json', '../sibling.json',
                                'hard.json']
                for (const target of denied) await assert.rejects(edit('*** Add File: ' + target + '\n+{}'))
                await assert.rejects(edit('*** Update File: owned.json\n*** Move to: opencode.json\n@@\n+{}'))
                await assert.rejects(edit('*** Delete File: owned.json'))
                """, guard.as_uri(), str(project)], check=True, timeout=15)

    def test_recover_does_not_repeat_automatic_export_of_existing_take(self):
        from kodi_agent_toolkit.walkthrough_jobs import _execute

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            take = root / "take"
            review = take / "review"
            review.mkdir(parents=True)
            manifest = review / "walkthrough.json"
            registry = root / "sites.json"
            request = {"operation": "recover", "take": str(take)}
            completed = {"state": "complete"}
            with (
                patch("kodi_agent_toolkit.walkthrough_run.recover", return_value=completed),
                patch("kodi_agent_toolkit.walkthrough_archive.publish_if_configured") as export,
            ):
                _execute(root, registry, request, lambda _: None)
                export.assert_called_once_with(take, registry, completed)
                export.reset_mock()
                manifest.touch()
                self.assertEqual(_execute(root, registry, request, lambda _: None), completed)
                export.assert_not_called()
