"""Private loopback OAuth authorization for a Linux desktop client."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from .youtube import (
    SCOPES,
    UploadError,
    lock_store,
    read_private,
    save_private,
    token_request,
)

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"


def authorize(client_file: Path, store: Path, port: int, print_link: bool) -> None:
    config = read_private(client_file)["installed"]
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    redirect = f"http://127.0.0.1:{port}/"
    callback: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            fields = parse_qs(parsed.query)
            states = fields.get("state", [])
            if (
                parsed.path != "/"
                or len(states) != 1
                or self.headers.get("Host") != f"127.0.0.1:{port}"
                or not hmac.compare_digest(states[0], state)
            ):
                self.send_response(400)
                self.end_headers()
                return
            codes = fields.get("code", [])
            callback["code"] = codes[0] if len(codes) == 1 else ""
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b"Return to the private Toolkit terminal.")

    if not 1024 <= port <= 65535:
        raise UploadError("Choose a loopback port between 1024 and 65535")
    with lock_store(store), HTTPServer(("127.0.0.1", port), Handler) as server:
        if (store / "oauth.json").exists():
            raise UploadError(
                "This store already has credentials. Use the documented owner renewal procedure"
            )
        link = (
            AUTH
            + "?"
            + urlencode(
                {
                    "client_id": config["client_id"],
                    "redirect_uri": redirect,
                    "response_type": "code",
                    "scope": " ".join(SCOPES),
                    "access_type": "offline",
                    "prompt": "consent",
                    "state": state,
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                }
            )
        )
        if print_link:
            print(link, flush=True)
        elif not webbrowser.open(link):
            raise UploadError(
                "Open a browser locally or use the documented SSH loopback workflow"
            )
        server.timeout = 1
        deadline = time.monotonic() + 180
        while not callback and time.monotonic() < deadline:
            server.handle_request()
        if not callback.get("code"):
            raise UploadError("Google authorization declined or timed out")
        result = token_request(
            {
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "grant_type": "authorization_code",
                "redirect_uri": redirect,
                "code": callback["code"],
                "code_verifier": verifier,
            }
        )
        if set(result.get("scope", "").split()) != set(SCOPES) or not result.get(
            "refresh_token"
        ):
            raise UploadError(
                "Google did not grant both requested scopes and offline access"
            )
        save_private(
            store / "oauth.json",
            {
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "refresh_token": result["refresh_token"],
            },
        )
    print(
        "YouTube authorization saved locally. The channel is verified before each upload."
    )
