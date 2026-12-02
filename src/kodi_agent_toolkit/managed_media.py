"""Submit one explicitly selected private review copy to Kodi Lab."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import SplitResult, urlsplit

LIMITS = {".png": ("screenshot", 8 * 1024**2), ".mp4": ("video", 64 * 1024**2)}
TITLE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,79}")
REVIEW_PATH = re.compile(r"/media-review/([0-9a-f]{32})")
MAX_REPLY = 64 * 1024


def _http_url(value: str) -> SplitResult:
    if (
        not value
        or not value.isascii()
        or any(ord(char) <= 32 or ord(char) >= 127 or char == "\\" for char in value)
    ):
        raise ValueError("Use an explicit Kodi Lab HTTP(S) address")
    target = urlsplit(value)
    if (
        target.scheme not in {"http", "https"}
        or not target.hostname
        or target.username is not None
        or target.query
        or target.fragment
    ):
        raise ValueError("Use an explicit Kodi Lab HTTP(S) address")
    return target


def _read_source(source: Path, maximum: int) -> bytes:
    before = source.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("Select one regular local PNG or silent H.264 MP4")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(source, flags), "rb") as file:
        opened = os.fstat(file.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise ValueError("The selected file changed before it could be read")
        data = file.read(maximum + 1)
        observed = os.fstat(file.fileno())
        if (
            observed.st_size != opened.st_size
            or observed.st_mtime_ns != opened.st_mtime_ns
            or observed.st_ctime_ns != opened.st_ctime_ns
        ):
            raise ValueError("The selected file changed while it was being read")
    if not data or len(data) > maximum:
        raise ValueError("The selected file is empty or exceeds its review size limit")
    return data


def submit_media(
    source: Path,
    endpoint: str,
    token_file: Path,
    *,
    title: str | None = None,
    web_origin: str | None = None,
    expected_sha256: str | None = None,
) -> dict[str, str | int]:
    """Send exact bytes and validate the bounded server receipt."""
    target = _http_url(endpoint)
    if target.path != "/mcp" or (
        target.scheme == "http"
        and target.hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError(
            "Use the authorized HTTPS or loopback HTTP Kodi Lab MCP endpoint"
        )
    web = _http_url(web_origin) if web_origin else target
    if web_origin and web.path not in {"", "/"}:
        raise ValueError("Use the Kodi Lab Web origin without a path")
    if source.suffix.lower() not in LIMITS:
        raise ValueError("Select one regular local PNG or silent H.264 MP4")
    kind, maximum = LIMITS[source.suffix.lower()]
    label = title if title is not None else source.stem
    if not TITLE.fullmatch(label):
        raise ValueError(
            "Use a short readable review name with letters, numbers and spaces"
        )
    data = _read_source(source, maximum)
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 is not None and expected_sha256 != digest:
        raise ValueError("The selected copy does not match the verified export digest")
    with token_file.open(encoding="ascii") as credential:
        token = credential.read(513).strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise ValueError("Use a private Kodi Lab bearer token file")
    connection_type = (
        http.client.HTTPSConnection
        if target.scheme == "https"
        else http.client.HTTPConnection
    )
    assert target.hostname is not None
    connection = connection_type(target.hostname, target.port, timeout=55)
    try:
        connection.request(
            "POST",
            target.path,
            body=data,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/vnd.kodi-lab.media-review",
                "Accept": "application/json",
                "X-Kodi-Lab-Media-Kind": kind,
                "X-Kodi-Lab-Media-Name": label,
                "X-Kodi-Lab-Media-SHA256": digest,
            },
        )
        response = connection.getresponse()
        payload = response.read(MAX_REPLY + 1)
        if len(payload) > MAX_REPLY:
            raise ValueError("Kodi Lab review reply exceeded its length limit")
    finally:
        connection.close()
    if response.status != 200:
        try:
            problem = json.loads(payload)
            code = problem.get("code") or problem.get("error")
        except (ValueError, AttributeError):
            code = None
        suffix = (
            f" ({code})"
            if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,96}", code)
            else ""
        )
        raise ValueError(
            f"Kodi Lab review submission returned HTTP {response.status}{suffix}"
        )
    try:
        receipt = json.loads(payload)["result"]
        path = receipt["path"]
        match = REVIEW_PATH.fullmatch(path)
        if (
            match is None
            or match[1] != receipt["id"]
            or digest != receipt["sha256"]
            or len(data) != receipt["size"]
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(
            "Unexpected review receipt. Verify the copy before retrying."
        ) from error
    return {
        "id": match[1],
        "review_url": f"{web.scheme}://{web.netloc}{path}",
        "sha256": digest,
        "bytes": len(data),
    }
