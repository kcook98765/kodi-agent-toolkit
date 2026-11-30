"""The optional client submits exact bytes and accepts a bounded Lab receipt."""

import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from threading import Thread

import unittest
from tempfile import TemporaryDirectory

from kodi_agent_toolkit.managed_media import submit_media


class ManagedMediaTests(unittest.TestCase):
    def test_media_handoff_and_receipt(self) -> None:
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        tmp_path = Path(storage.name)
        media = tmp_path / "Example.png"
        bits = b"exact selected file bytes"
        media.write_bytes(bits)
        token = tmp_path / "token"
        token.write_text("A" * 43 + "\n", encoding="ascii")
        digest = hashlib.sha256(bits).hexdigest()
        identity = "1" * 32
        received = []

        class Listener(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                received.append(
                    (
                        self.path,
                        self.headers["Authorization"],
                        self.headers["X-Kodi-Lab-Media-Name"],
                        self.headers["X-Kodi-Lab-Media-SHA256"],
                        self.rfile.read(int(self.headers["Content-Length"])),
                    )
                )
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {
                            "result": {
                                "id": identity,
                                "path": f"/media-review/{identity}",
                                "size": len(bits),
                                "sha256": digest,
                            }
                        }
                    ).encode()
                )

        with HTTPServer(("127.0.0.1", 0), Listener) as server:
            server.timeout = 3
            thread = Thread(target=server.handle_request)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}/mcp"
            try:
                receipt = submit_media(
                    media, url, token, web_origin="https://lab.example.test"
                )
            finally:
                thread.join(timeout=4)
        assert received == [("/mcp", "Bearer " + "A" * 43, "Example", digest, bits)]
        assert receipt == {
            "id": identity,
            "review_url": "https://lab.example.test/media-review/" + identity,
            "sha256": digest,
            "bytes": len(bits),
        }
        assert media.read_bytes() == bits

    def test_refuse_unsafe_destination_name_and_source(self) -> None:
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        tmp_path = Path(storage.name)
        selected = tmp_path / "image.png"
        selected.write_bytes(b"fixture")
        linked = tmp_path / "link.png"
        try:
            linked.symlink_to(selected)
        except OSError:
            linked = None
        token = tmp_path / "token"
        for url in (
            "http://lab.example.test/mcp",
            "http://127.0.0.1/other",
            "https://user:password@lab.example.test/mcp",
        ):
            with self.assertRaises(ValueError):
                submit_media(selected, url, token)
        if linked is not None:
            with self.assertRaises(ValueError):
                submit_media(linked, "http://127.0.0.1/mcp", token)
        with self.assertRaises(ValueError):
            submit_media(selected, "http://127.0.0.1/mcp", token, title="../escape")
        with self.assertRaises(ValueError):
            submit_media(
                selected,
                "http://127.0.0.1/mcp",
                token,
                web_origin="https://lab.test/path",
            )
