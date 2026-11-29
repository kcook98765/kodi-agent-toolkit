"""Owner-operated YouTube upload and resumable recovery on Linux."""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import stat
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from http.client import HTTPException
from pathlib import Path
from typing import BinaryIO, NamedTuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import publication as pub

GOOGLE = "https://www.googleapis.com"
UPLOAD = GOOGLE + "/upload/youtube/v3/"
API = GOOGLE + "/youtube/v3/"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
NOTICE = """This optional command uses YouTube API Services. By using it, you agree
to the YouTube Terms of Service at https://www.youtube.com/t/terms.
Google Privacy Policy: https://policies.google.com/privacy
Toolkit privacy notice: https://github.com/kcook98765/kodi-agent-toolkit/blob/main/docs/publication.md#youtube-privacy
Revoke Google account access at https://myaccount.google.com/permissions.
"""
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
)
CHANNEL = r"UC[A-Za-z0-9_-]{22}"
VIDEO_ID = r"[A-Za-z0-9_-]{11}"
CHUNK = 4 * 1024**2
TRANSIENT = {0, 429, 500, 502, 503, 504}


class UploadError(ValueError):
    """Sanitized operator-facing error."""


class Response(NamedTuple):
    status: int
    headers: Mapping[str, str]
    body: bytes

    def document(self) -> dict:
        try:
            data = json.loads(self.body)
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeError):
            pass
        raise UploadError("YouTube returned an invalid response")


Transport = Callable[[str, str, Mapping[str, str], bytes | None], Response]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def http(
    method: str, url: str, headers: Mapping[str, str], body: bytes | None
) -> Response:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc not in {"www.googleapis.com", "oauth2.googleapis.com"}
        or parsed.fragment
    ):
        raise UploadError("Unexpected Google HTTPS endpoint")
    try:
        request = Request(url, headers=dict(headers), method=method, data=body)
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        try:
            response = opener.open(request, timeout=40)
        except HTTPError as error:
            response = error
        with response:
            return Response(
                response.code,
                {k.lower(): v for k, v in response.headers.items()},
                response.read(256 * 1024),
            )
    except (OSError, URLError, HTTPException):
        raise UploadError("Google request interrupted") from None


def private_directory(root: Path) -> None:
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise UploadError("Use an owner-only local state directory")


def read_private(path: Path) -> dict:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or info.st_size > 64 * 1024
        ):
            raise UploadError("Use an owner-only regular credential or receipt file")
        value = json.load(stream)
    if not isinstance(value, dict):
        raise UploadError("Invalid local publication state")
    return value


def save_private(path: Path, value: dict) -> None:
    fd, name = tempfile.mkstemp(prefix=".publication-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(pub._json(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


@contextlib.contextmanager
def lock_store(root: Path) -> Iterator[None]:
    private_directory(root)
    fd = os.open(root / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise UploadError(
                "A local YouTube operation already holds the state lock"
            ) from None
        yield


def token_request(parameters: dict[str, str], transport: Transport = http) -> dict:
    response = transport(
        "POST",
        TOKEN,
        {"Content-Type": "application/x-www-form-urlencoded"},
        urlencode(parameters).encode(),
    )
    if response.status != 200:
        raise UploadError(f"Google OAuth refused the request (HTTP {response.status})")
    result = response.document()
    if result.get("token_type", "").lower() != "bearer" or not result.get(
        "access_token"
    ):
        raise UploadError("Google OAuth response lacks a usable access token")
    return result


def access_token(store: Path) -> str:
    record = read_private(store / "oauth.json")
    result = token_request(
        {
            "grant_type": "refresh_token",
            **{
                name: record[name]
                for name in ("client_id", "client_secret", "refresh_token")
            },
        }
    )
    if "refresh_token" in result:
        record["refresh_token"] = result["refresh_token"]
        save_private(store / "oauth.json", record)
    return result["access_token"]


def _query(base: str, endpoint: str, **query: str) -> str:
    return base + endpoint + "?" + urlencode(query)


def _status(response: Response, operation: str, *allowed: int) -> Response:
    if response.status not in allowed:
        raise UploadError(f"YouTube {operation} returned HTTP {response.status}")
    return response


def _session_url(value: object) -> str:
    if not isinstance(value, str):
        raise UploadError("YouTube did not return a resumable session")
    parsed = urlsplit(value)
    if (
        (parsed.scheme, parsed.netloc, parsed.path)
        != ("https", "www.googleapis.com", "/upload/youtube/v3/videos")
        or not parsed.query
        or parsed.fragment
    ):
        raise UploadError("YouTube returned an unexpected resumable endpoint")
    return value


def _offset(response: Response, size: int) -> int:
    if response.status == 404:
        raise UploadError(
            "The upload session expired. Reconcile the channel in YouTube Studio before any new upload"
        )
    _status(response, "resume probe", 308)
    received = response.headers.get("range")
    if received is None:
        return 0
    match = re.fullmatch(r"bytes=0-([0-9]+)", received)
    if match is None or not 0 < (offset := int(match[1]) + 1) < size:
        raise UploadError("YouTube reported an invalid resumable offset")
    return offset


def _transfer(
    api: Transport,
    url: str,
    clip: BinaryIO,
    size: int,
    wait: Callable[[float], None],
) -> str:
    failures = 0
    position = 0
    probe = True
    while failures <= 4:
        headers = {"Content-Range": f"bytes */{size}"}
        data = b""
        if not probe:
            clip.seek(position)
            data = clip.read(min(CHUNK, size - position))
            headers = {
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes {position}-{position + len(data) - 1}/{size}",
            }
        try:
            response = api("PUT", url, headers, data)
        except UploadError:
            response = Response(0, {}, b"")
        if response.status in TRANSIENT:
            failures += 1
            if failures <= 4:
                retry_after = response.headers.get("retry-after", "")
                delay = (
                    min(30, int(retry_after))
                    if retry_after.isdecimal() and len(retry_after) <= 6
                    else 2 ** (failures - 1)
                )
                wait(delay)
            probe = True
            continue
        if response.status in {200, 201}:
            return pub._match(VIDEO_ID, response.document()["id"])
        offset = _offset(response, size)
        if offset < position or (not probe and offset > position + len(data)):
            raise UploadError("YouTube returned an inconsistent resumable offset")
        if not probe and offset == position:
            failures += 1
            wait(min(8, 2 ** (failures - 1)))
        position, probe = offset, False
    raise UploadError(
        "Retry budget exhausted. Resume using the same package and state directory"
    )


@contextlib.contextmanager
def _verified_clip(path: Path, item: dict, store: Path) -> Iterator[BinaryIO]:
    size = item["bytes"]
    if type(size) is not int or not 0 < size <= 512 * 1024**2:
        raise UploadError("Invalid approved video size")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source, tempfile.TemporaryFile(dir=store) as copy:
        observed = os.fstat(source.fileno())
        if not stat.S_ISREG(observed.st_mode) or observed.st_size != size:
            raise UploadError("Approved video size differs")
        digest = hashlib.sha256()
        remaining = size
        while remaining:
            block = source.read(min(remaining, 1024 * 1024))
            if not block:
                raise UploadError("Approved video was truncated")
            digest.update(block)
            copy.write(block)
            remaining -= len(block)
        if source.read(1) or digest.hexdigest() != item["sha256"]:
            raise UploadError("Approved video digest differs")
        yield copy


def upload(
    package: Path,
    approval_path: Path,
    store: Path,
    *,
    transport: Transport = http,
    token: Callable[[Path], str] = access_token,
    wait: Callable[[float], None] = time.sleep,
) -> dict:
    manifest, digest = pub.read_sealed(package / "publication.json")
    approval = read_private(approval_path)
    if manifest["schema"] != "kodi-toolkit-youtube-publication-v1":
        raise UploadError("Expected a YouTube publication package")
    channel = pub._match(CHANNEL, manifest["channel"])
    visibility = pub._match(r"private|unlisted|public", manifest["visibility"])
    rows = manifest["files"]
    files = {row["file"]: row for row in rows}
    if len(rows) != 2 or set(files) != {"video.mp4", "thumbnail.png"}:
        raise UploadError("Expected the approved video and thumbnail")
    hashes = {
        name: pub._match(r"[a-f0-9]{64}", row["sha256"]) for name, row in files.items()
    }
    if approval != {
        "mode": "actual-youtube",
        "manifest_sha256": digest,
        "channel": channel,
        "visibility": visibility,
        "files": hashes,
    }:
        raise UploadError(
            "Exact approval must bind the manifest, channel, visibility and both media digests"
        )
    title = pub._text(manifest["title"], 100)
    description = pub._text(manifest["description"], 5000, multiline=True)
    if (
        type(manifest["made_for_kids"]) is not bool
        or title != manifest["title"]
        or description != manifest["description"]
        or len(description.encode()) > 5000
        or any(char in title + description for char in "<>")
    ):
        raise UploadError("Invalid title, description or audience setting")
    thumb = pub._bytes(package / "thumbnail.png", files["thumbnail.png"], 16 * 1024**2)
    if not thumb.startswith(b"\x89PNG\r\n\x1a\n"):
        raise UploadError("Expected a PNG thumbnail")
    return _run_upload(
        package,
        store,
        manifest,
        approval,
        files["video.mp4"],
        thumb,
        title,
        description,
        transport,
        token,
        wait,
    )


def _run_upload(
    package: Path,
    store: Path,
    manifest: dict,
    approval: dict,
    asset: dict,
    thumbnail: bytes,
    title: str,
    description: str,
    transport: Transport,
    token: Callable[[Path], str],
    wait: Callable[[float], None],
) -> dict:
    channel = approval["channel"]
    visibility = approval["visibility"]
    journal = store / (channel + "-" + asset["sha256"] + ".json")
    with lock_store(store), _verified_clip(package / "video.mp4", asset, store) as clip:
        record = read_private(journal) if journal.exists() else {}
        if record and record["approval"] != approval:
            raise UploadError(
                "These video bytes already have an upload record for this channel"
            )
        access = token(store)

        def api(
            method: str, url: str, headers: Mapping[str, str], body: bytes | None
        ) -> Response:
            return transport(
                method, url, {**headers, "Authorization": "Bearer " + access}, body
            )

        channels = _status(
            api("GET", _query(API, "channels", part="id", mine="true"), {}, None),
            "channel verification",
            200,
        ).document()
        if [entry["id"] for entry in channels["items"]] != [channel] or channels.get(
            "nextPageToken"
        ):
            raise UploadError(
                "The authenticated channel differs from the approved destination"
            )
        if not record:
            record = {"approval": approval, "state": "starting"}
            save_private(journal, record)
            body = pub._json(
                {
                    "snippet": {"title": title, "description": description},
                    "status": {
                        "privacyStatus": visibility,
                        "selfDeclaredMadeForKids": manifest["made_for_kids"],
                    },
                }
            )
            response = _status(
                api(
                    "POST",
                    _query(
                        UPLOAD, "videos", uploadType="resumable", part="snippet,status"
                    ),
                    {
                        "Content-Type": "application/json; charset=UTF-8",
                        "X-Upload-Content-Type": "video/mp4",
                        "X-Upload-Content-Length": str(asset["bytes"]),
                    },
                    body,
                ),
                "session creation",
                200,
                201,
            )
            record.update(
                state="uploading",
                session=_session_url(response.headers.get("location")),
            )
            save_private(journal, record)
        if record["state"] == "starting":
            raise UploadError(
                "The attempted insert is ambiguous. Check YouTube Studio before any new upload"
            )
        if record["state"] == "uploading":
            identity = _transfer(
                api, _session_url(record["session"]), clip, asset["bytes"], wait
            )
            record = {"approval": approval, "state": "accepted", "video_id": identity}
            save_private(journal, record)
        identity = pub._match(VIDEO_ID, record["video_id"])
        receipt = _finish(
            api, journal, record, thumbnail, manifest["made_for_kids"], identity
        )
        save_private(journal.with_suffix(".receipt.json"), receipt)
        return receipt


def _finish(
    api: Transport,
    journal: Path,
    record: dict,
    thumbnail: bytes,
    audience: bool,
    identity: str,
) -> dict:
    approval = record["approval"]
    query = _query(API, "videos", part="snippet,status,processingDetails", id=identity)
    listing = _status(api("GET", query, {}, None), "processing check", 200).document()
    items = listing["items"]
    if not items:
        return {
            **approval,
            "video_id": identity,
            "upload": "accepted",
            "processing": "pending",
            "thumbnail": "pending",
            "playback": "pending",
        }
    if (
        len(items) != 1
        or items[0]["id"] != identity
        or items[0]["snippet"]["channelId"] != approval["channel"]
    ):
        raise UploadError("YouTube returned a different video or channel")
    entry = items[0]
    status = entry["status"]
    if (
        status["privacyStatus"] != approval["visibility"]
        or status.get("selfDeclaredMadeForKids") is not audience
    ):
        raise UploadError(
            "YouTube reported settings different from the approved visibility or audience"
        )
    processing = pub._match(
        r"processing|succeeded|failed|terminated",
        entry.get("processingDetails", {}).get("processingStatus", "processing"),
    )
    playable = processing == "succeeded" and status.get("uploadStatus") == "processed"
    # Wait for processing before setting thumbnails, including YouTube Shorts.
    if playable and record["state"] == "accepted":
        _status(
            api(
                "POST",
                _query(UPLOAD, "thumbnails/set", uploadType="media", videoId=identity),
                {"Content-Type": "image/png"},
                thumbnail,
            ),
            "thumbnail upload",
            200,
            201,
        )
        record["state"] = "thumbnail-set"
        save_private(journal, record)
    return {
        **approval,
        "video_id": identity,
        "upload": "accepted",
        "processing": processing,
        "thumbnail": "set" if record["state"] == "thumbnail-set" else "pending",
        "playback": "ready-for-owner-check" if playable else "pending",
    }


def disconnect(store: Path) -> None:
    with lock_store(store):
        credential = store / "oauth.json"
        record = read_private(credential)
        response = http(
            "POST",
            REVOKE,
            {"Content-Type": "application/x-www-form-urlencoded"},
            urlencode({"token": record["refresh_token"]}).encode(),
        )
        if response.status != 200:
            raise UploadError(
                "Google did not confirm revocation. Revoke in Google Account settings and remove local data"
            )
        credential.unlink()
        for path in store.iterdir():
            if re.fullmatch(CHANNEL + r"-[a-f0-9]{64}(?:\.receipt)?\.json", path.name):
                path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    author = modes.add_parser("authorize")
    author.add_argument("desktop_client", type=Path)
    author.add_argument("store", type=Path)
    author.add_argument("--port", type=int, default=8765)
    author.add_argument("--print-browser-link", action="store_true")
    remove = modes.add_parser("disconnect")
    remove.add_argument("store", type=Path)
    actual = modes.add_parser("upload")
    for field in ("package", "approval", "store"):
        actual.add_argument(field, type=Path)
    args = parser.parse_args()
    if not os.isatty(0) or not os.isatty(1):
        parser.exit(2, "Run this owner operation in a private interactive terminal.\n")
    try:
        print(NOTICE)
        if args.mode == "authorize":
            from .youtube_oauth import authorize

            if (
                input(
                    "Accept these terms and connect this local client? Type CONNECT: "
                )
                != "CONNECT"
            ):
                raise UploadError("Authorization cancelled")
            authorize(
                args.desktop_client, args.store, args.port, args.print_browser_link
            )
        elif args.mode == "disconnect":
            if (
                input(
                    "Revoke access and remove local upload receipts? Type DISCONNECT: "
                )
                != "DISCONNECT"
            ):
                raise UploadError("Disconnect cancelled")
            disconnect(args.store)
        else:
            result = upload(args.package, args.approval, args.store)
            print(pub._json(result).decode(), end="")
    except UploadError as error:
        parser.exit(2, str(error) + "\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError):
        parser.exit(
            2,
            "YouTube request failed. Check the local inputs and retained upload state.\n",
        )


if __name__ == "__main__":
    main()
