import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from kodi_agent_toolkit import github_media, publication


class Operations(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def document(self, name, value):
        path = self.root / name
        path.write_bytes(publication._json(value))
        path.chmod(0o600)
        return path

    def asset(self, name, value):
        (self.root / name).write_bytes(value)
        return {
            "file": name,
            "sha256": hashlib.sha256(value).hexdigest(),
            "bytes": len(value),
        }

    def test_isolated_commit_and_simulated_repository_write(self):
        bare = self.root / "origin"
        work = self.root / "checkout"

        def git(*args, cwd=None):
            return (
                subprocess.check_output(["git", *args], cwd=cwd, stderr=subprocess.PIPE)
                .decode()
                .strip()
            )

        git("init", "--bare", "--initial-branch=main", str(bare))
        git("clone", str(bare), str(work))
        git("config", "user.email", "fixture@example.invalid", cwd=work)
        git("config", "user.name", "Publication Fixture", cwd=work)
        (work / "existing.txt").write_text("base", encoding="utf-8")
        git("add", "existing.txt", cwd=work)
        git("commit", "-m", "Initialize fixture", cwd=work)
        git("push", "origin", "main", cwd=work)
        base = git("rev-parse", "HEAD", cwd=work)
        (work / "existing.txt").write_text("unrelated dirty work", encoding="utf-8")
        git("add", "existing.txt", cwd=work)
        status = git("status", "--porcelain", cwd=work)
        self.asset("unselected.png", b"unselected private derivative")
        row = {
            **self.asset("home.png", b"reviewed screenshot"),
            "kind": "native_screenshot",
            "destination": "review/home.png",
        }
        binding = {
            "repository": "owner/demo",
            "base_branch": "main",
            "base_revision": base,
            "workflow": "pull-request",
        }
        manifest = self.document(
            "publication.json",
            {
                "schema": "kodi-toolkit-github-publication-v1",
                **binding,
                "files": [row],
            },
        )
        approval = self.document(
            "approve.json",
            {
                "mode": "simulated-github-commit",
                **binding,
                "manifest_sha256": publication._hash_file(manifest),
            },
        )
        with self.assertRaises(ValueError):
            github_media.create_commit(self.root, approval, work)
        result = github_media.create_commit(self.root, approval, work, simulate=True)
        git("push", "origin", result["commit"] + ":refs/heads/reviewed", cwd=work)
        self.assertEqual(
            git("ls-tree", "-r", "--name-only", "reviewed", cwd=bare),
            "existing.txt\nreview/home.png",
        )
        self.assertEqual(
            git("show", "reviewed:review/home.png", cwd=bare), "reviewed screenshot"
        )
        self.assertEqual(git("show", "reviewed:existing.txt", cwd=bare), "base")
        self.assertEqual(git("status", "--porcelain", cwd=work), status)
        (self.root / "home.png").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            github_media.create_commit(self.root, approval, work, simulate=True)

    @unittest.skipUnless(os.name == "posix", "Owner upload client is Linux-only")
    def test_youtube_journal_resumes_after_final_response_loss(self):
        from kodi_agent_toolkit import youtube

        channel = "UC" + "a" * 22
        identity = "a" * 11
        rows = [
            self.asset("video.mp4", b"test video data"),
            self.asset("thumbnail.png", b"\x89PNG\r\n\x1a\ntest thumbnail"),
        ]
        manifest = self.document(
            "publication.json",
            {
                "schema": "kodi-toolkit-youtube-publication-v1",
                "channel": channel,
                "visibility": "private",
                "made_for_kids": False,
                "title": "Test demonstration",
                "description": "Local mock service",
                "files": rows,
            },
        )
        approval = self.document(
            "approve.json",
            {
                "mode": "actual-youtube",
                "channel": channel,
                "visibility": "private",
                "manifest_sha256": publication._hash_file(manifest),
                "files": {row["file"]: row["sha256"] for row in rows},
            },
        )
        store = self.root / "state"
        requests = []
        accepted = False
        session = youtube.UPLOAD + "videos?upload_id=fixture"

        def response(code, data=None, **headers):
            return youtube.Response(code, headers, json.dumps(data).encode())

        def mock(method, url, headers, body):
            nonlocal accepted
            requests.append((method, url))
            self.assertIn("Authorization", headers)
            if url.startswith(youtube.API + "channels?"):
                return response(200, {"items": [{"id": channel}]})
            if url.startswith(youtube.UPLOAD + "videos?uploadType"):
                meta = json.loads(body)
                self.assertEqual(meta["status"]["privacyStatus"], "private")
                return response(200, location=session)
            if method == "PUT":
                if not body:
                    return (
                        response(201, {"id": identity}) if accepted else response(308)
                    )
                self.assertEqual(body, b"test video data")
                accepted = True
                raise KeyboardInterrupt
            if url.startswith(youtube.API + "videos?"):
                return response(
                    200,
                    {
                        "items": [
                            {
                                "id": identity,
                                "snippet": {"channelId": channel},
                                "status": {
                                    "privacyStatus": "private",
                                    "selfDeclaredMadeForKids": False,
                                    "uploadStatus": "processed",
                                },
                                "processingDetails": {"processingStatus": "succeeded"},
                            }
                        ]
                    },
                )
            if url.startswith(youtube.UPLOAD + "thumbnails/set"):
                self.assertEqual(body, (self.root / "thumbnail.png").read_bytes())
                return response(200, {})
            self.fail("Unexpected network request")

        def perform():
            return youtube.upload(
                self.root,
                approval,
                store,
                transport=mock,
                token=lambda _: "fixture",
                wait=lambda _: None,
            )

        with self.assertRaises(KeyboardInterrupt):
            perform()
        result = perform()
        self.assertEqual(result["video_id"], identity)
        self.assertEqual(result["processing"], "succeeded")
        self.assertEqual(result["thumbnail"], "set")
        self.assertEqual(perform(), result)
        self.assertEqual(
            sum(
                url.startswith(youtube.UPLOAD + "videos?uploadType")
                for _, url in requests
            ),
            1,
        )
        self.assertEqual(
            sum(
                url.startswith(youtube.UPLOAD + "thumbnails/set") for _, url in requests
            ),
            1,
        )
        (receipt,) = store.glob("*.receipt.json")
        self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("upload_id", receipt.read_text())

        (self.root / "video.mp4").write_bytes(b"altered video data")
        with self.assertRaises(ValueError):
            perform()

    @unittest.skipUnless(os.name == "posix", "Owner upload client is Linux-only")
    def test_resumable_timeout_probes_authoritative_offset(self):
        from io import BytesIO

        from kodi_agent_toolkit import youtube

        data = b"abcdefghij"
        replies = iter(
            [
                (b"", "bytes */10", youtube.Response(308, {}, b"")),
                (
                    data,
                    "bytes 0-9/10",
                    youtube.Response(503, {"retry-after": "2"}, b""),
                ),
                (b"", "bytes */10", youtube.Response(308, {"range": "bytes=0-3"}, b"")),
                (
                    b"efghij",
                    "bytes 4-9/10",
                    youtube.Response(201, {}, b'{"id":"aaaaaaaaaaa"}'),
                ),
            ]
        )
        delays = []

        def mock(method, url, headers, body):
            expected, requested, result = next(replies)
            self.assertEqual(
                (method, body, headers["Content-Range"]), ("PUT", expected, requested)
            )
            return result

        self.assertEqual(
            youtube._transfer(mock, "fixture", BytesIO(data), len(data), delays.append),
            "aaaaaaaaaaa",
        )
        self.assertEqual(delays, [2])
