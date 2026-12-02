"""Fixed managed GUI adapter for deterministic local walkthrough replay."""

import base64
from contextlib import contextmanager
import http.client
import json
import os
import signal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

from . import video
from .walkthrough import EVIDENCE_BYTES, capture_binding, recording_settings, replay, timestamp, validate

MAX_REPLY = 256 * 1024


class ManagedGui:
    def __init__(self, endpoint: str, token_file: Path, generation: str, *, timeout: int = 10) -> None:
        url = urlsplit(endpoint)
        if (not url.hostname or url.username is not None or url.query or url.fragment
                or not url.path.endswith("/mcp") or not (
                    url.scheme == "https" or url.scheme == "http"
                    and url.hostname in {"localhost", "127.0.0.1", "::1"})):
            raise ValueError("Use the designated isolated Kodi Lab MCP endpoint")
        with token_file.open(encoding="ascii") as stream:
            token = stream.read(45).strip()
        if not (len(token) == 43 and all(char.isascii() and (char.isalnum() or char in "_-")
                                         for char in token)):
            raise ValueError("Expected a private Kodi Lab bearer token file")
        connection = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        self.connection = connection(url.hostname, url.port, timeout=timeout)
        self.path = url.path
        self.generation = generation
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream", "Connection": "close"}
        self.request_id = 0

    def _rpc(self, method: str, params: dict, *, notification: bool = False,
             limit: int = MAX_REPLY) -> dict:
        self.request_id += 1
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            payload["id"] = self.request_id
        self.connection.request("POST", self.path, json.dumps(payload), self.headers)
        with self.connection.getresponse() as response:
            if response.status not in (200, 202):
                raise ValueError(f"Lab MCP returned HTTP {response.status} for {method}")
            if session_id := response.getheader("Mcp-Session-Id"):
                self.headers["Mcp-Session-Id"] = session_id
            if notification:
                response.read(MAX_REPLY + 1)
                return {}
            if response.getheader("Content-Type", "").startswith("application/json"):
                data = self._parse(response.read(limit + 1), limit)
                if data.get("id") == self.request_id and isinstance(data.get("result"), dict):
                    return data["result"]
            else:
                remaining = limit
                while remaining > 0 and (line := response.readline(remaining + 1)):
                    remaining -= len(line)
                    if remaining >= 0 and line.startswith(b"data: "):
                        data = self._parse(line[6:], limit)
                        if data.get("id") == self.request_id:
                            if isinstance(data.get("result"), dict):
                                return data["result"]
                            break
        raise ValueError(f"Lab MCP did not return a valid result for {method}")

    @staticmethod
    def _parse(payload: bytes, limit: int) -> dict:
        if len(payload) > limit:
            raise ValueError("Lab MCP response exceeded its size limit")
        return json.loads(payload)

    def connect(self) -> None:
        result = self._rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                         "clientInfo": {"name": "kodi-toolkit-walkthrough",
                                                        "version": "1"}})
        self.headers["MCP-Protocol-Version"] = result["protocolVersion"]
        self._rpc("notifications/initialized", {}, notification=True)
        names = {tool["name"] for tool in self._rpc("tools/list", {})["tools"]}
        if not {"managed_gui", "managed_navigate"} <= names:
            raise ValueError("The designated credential lacks managed GUI replay capabilities")

    def _call(self, tool: str, **arguments: str) -> Any:
        result = self._rpc("tools/call", {"name": tool, "arguments": arguments})
        if result.get("isError"):
            raise ValueError(f"Lab refused {tool}. Inspect ownership and GUI before retrying")
        return json.loads(result["content"][0]["text"])["result"]

    def gui(self) -> dict[str, str]:
        result = self._call("managed_gui", generation=self.generation)
        return {"window": result["currentwindow"]["label"],
                "focus": result["currentcontrol"]["label"], "skin": result["skin"]["id"]}

    def navigate(self, action: str) -> None:
        self._call("managed_navigate", generation=self.generation, action=action)

    def screen(self, destination: Path) -> None:
        result = self._rpc("tools/call", {"name": "managed_screen",
                           "arguments": {"generation": self.generation}}, limit=12 * 1024**2)
        items = result.get("content", [])
        if result.get("isError") or len(items) != 1 or items[0].get("mimeType") != "image/png":
            raise ValueError("The assigned Lab did not return a native GUI screenshot")
        png = base64.b64decode(items[0]["data"], validate=True)
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Expected a native PNG snapshot")
        with video.private_output(destination) as (stream, _):
            stream.write(png)

    def recording_status(self, recording: str) -> dict:
        return self._call("managed_recording_status", recording=recording)


def verify_environment(manifest: Path, endpoint: str, token_file: Path) -> dict:
    """Check the live environment identities that managed MCP can attest."""
    environment = validate(video.read_plan(manifest))["environment"]
    gui = ManagedGui(endpoint, token_file, environment["generation"])
    try:
        gui.connect()
        return verify_live_environment(gui, environment)
    finally:
        gui.connection.close()


def verify_live_environment(gui: ManagedGui, environment: dict) -> dict:
    generation = environment["generation"]
    status = gui._call("managed_status", generation=generation)
    if status.get("state") != "ready" or status.get("generation") != generation:
        raise ValueError("The requested managed generation is not ready")
    version = status.get("bridge", {}).get("kodi_version")
    if version != environment["kodi_version"]:
        raise ValueError("Native Kodi version differs from the resolved manifest")
    if gui.gui()["skin"] != environment["skin"]["id"]:
        raise ValueError("Active Kodi skin differs from the resolved manifest")
    rows = gui._call("managed_addon_inventory", generation=generation)
    inventory = {row["addonid"]: row for row in rows}
    packages = []
    for item in [environment["skin"], *environment["addons"]]:
        row = inventory.get(item["id"], {})
        if row.get("version") != item["version"] or row.get("enabled") is not True:
            raise ValueError(f"Verify the exact enabled version of {item['id']}")
        packages.append({"id": item["id"], "version": row["version"]})
    library = status.get("sample_library") or {}
    if "library_pack" in environment and (
        library.get("pack") != environment["library_pack"] or library.get("state") != "mounted"
    ):
        raise ValueError("The requested built-in sample library is not mounted")
    return {"generation": generation, "kodi_version": version, "packages": packages,
            "sample_pack": library.get("pack")}


def replay_mcp(manifest: Path, endpoint: str, token_file: Path, *, receipt: Path | None = None,
               events: Path | None = None) -> dict:
    plan = validate(video.read_plan(manifest))
    if any("actions" not in step for step in plan["steps"]):
        raise ValueError("Choose a fully replayable manifest or drive the checkpoints live")
    if (receipt is None) != (events is None):
        raise ValueError("Supply both an active recording receipt and an unused event path")
    capture = video.read_plan(receipt) if receipt else None
    binding = capture_binding(capture, plan, "recording") if capture is not None else None
    gui = ManagedGui(endpoint, token_file, plan["environment"]["generation"])
    try:
        gui.connect()
        if events is None or binding is None:
            replay(plan, gui.gui, gui.navigate)
        else:
            active = gui.recording_status(binding["recording"])
            if capture_binding(active, plan, "recording") != binding:
                raise ValueError("The live Lab recording does not match this take")
            log: dict = {**binding, "events": []}
            with video.private_output(events) as (stream, _):
                replay(plan, gui.gui, gui.navigate, anchor=log["started_at"],
                       on_checkpoint=log["events"].append)
                stream.write((json.dumps(log, ensure_ascii=False, indent=2) + "\n").encode())
    finally:
        gui.connection.close()
    return {"steps": len(plan["steps"]), "result": "verified"}


def _wait_recording(gui: ManagedGui, identifier: str, state: str) -> dict:
    from time import monotonic, sleep

    deadline = monotonic() + 45
    while monotonic() < deadline:
        receipt = gui.recording_status(identifier)
        if receipt.get("state") == state and receipt.get("started_at"):
            return receipt
        if receipt.get("state") in {"failed", "error", "ready"}:
            break
        sleep(.25)
    raise ValueError(f"Lab recording {identifier} did not reach {state}")


def _write_json(path: Path, value: dict) -> None:
    with video.private_output(path) as (stream, _):
        stream.write((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


@contextmanager
def defer_stop_signal():
    """Keep the identity of an acquired lease or recording through cooperative TERM."""
    if not hasattr(signal, "pthread_sigmask"):
        yield
        return
    old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


def capture_replay(manifest: Path, endpoint: str, token_file: Path, destination: Path,
                   preset: str, seconds: int, *, render_take: bool = True) -> dict:
    """Drive one previously rehearsed take on still-owned Kodi and retain its original."""
    plan = validate(video.read_plan(manifest))
    from .walkthrough_pacing import check_holds

    check_holds(plan)
    plan["recording_settings"] = recording_settings(plan, preset, seconds)
    if any("actions" not in step for step in plan["steps"]):
        raise ValueError("Capture replay requires fixed actions for every checkpoint")
    generation = plan["environment"]["generation"]
    verified = verify_environment(manifest, endpoint, token_file)
    destination.mkdir(mode=0o700)
    _write_json(destination / "resolved-plan.json", plan)
    gui = ManagedGui(endpoint, token_file, generation)
    try:
        gui.connect()
        observed = gui.gui()
        if any(observed.get(key) != value for key, value in plan["start"].items()):
            raise ValueError("Walkthrough starting GUI state did not match")
        identifier = None
        ended = None
        try:
            with defer_stop_signal():
                start = gui._call("managed_recording_start", generation=generation,
                                  preset=preset, seconds=str(seconds))
                identifier = start["recording"]
                _write_json(destination / "start.json", start)
            state = _wait_recording(gui, identifier, "recording")
            binding = capture_binding(state, plan, "recording")
            events: list[dict] = []
            with (destination / "checkpoints.jsonl").open("x", encoding="utf-8") as journal:
                def persist(row: dict) -> None:
                    journal.write(json.dumps(row, ensure_ascii=False) + "\n")
                    journal.flush()
                    os.fsync(journal.fileno())

                def checkpoint(row: dict) -> None:
                    verified = {**row, "verified_ms": timestamp(binding["started_at"])}
                    persist(verified)
                    events.append(verified)

                persist(binding)
                replay(plan, gui.gui, gui.navigate, anchor=binding["started_at"],
                       on_checkpoint=checkpoint, record_inputs=True)
                ended = gui.recording_status(identifier)
                if ended.get("state") != "recording":
                    raise ValueError("The recorder stopped before the full replay was verified")
                if capture_binding(ended, plan, "recording") != binding:
                    raise ValueError("The final replay observation belongs to a different recording")
                _write_json(destination / "events.json", {**binding, "events": events})
        except KeyboardInterrupt:
            # HTTP cancellation can leave a pending response on this connection.
            gui.connection.close()
            raise
        finally:
            if identifier is not None:
                final = ended
                if final is None or final.get("state") != "ready":
                    gui._call("managed_recording_stop", recording=identifier)
                    final = _wait_recording(gui, identifier, "ready")
                _write_json(destination / "receipt.json", final)
    finally:
        gui.connection.close()
    result = {"environment": verified, "recording": identifier}
    if render_take:
        result.update(collect_capture(destination, endpoint, token_file))
    return result


def collect_capture(destination: Path, endpoint: str, token_file: Path) -> dict:
    """Retrieve the matched source and finish only a verified complete timeline."""
    from .media_production import _hash
    from .walkthrough import render

    manifest = destination / "resolved-plan.json"
    plan = validate(video.read_plan(manifest))
    start = video.read_plan(destination / "start.json")
    identifier = start["recording"]
    if not video.ID_PATTERN.fullmatch(identifier):
        raise ValueError("Use the retained Lab recording ID")
    receipt = destination / "receipt.json"
    original = destination / "original.mp4"
    if receipt.exists():
        final = video.read_plan(receipt)
    else:
        gui = ManagedGui(endpoint, token_file, plan["environment"]["generation"])
        try:
            gui.connect()
            final = gui.recording_status(identifier)
        finally:
            gui.connection.close()
    capture_binding(final, plan, "ready")
    if any(start.get(key) != final.get(key) for key in ("recording", "generation", "incarnation")):
        raise ValueError("The finalized recording does not match the capture start")
    if not receipt.exists():
        _write_json(receipt, final)
    if not original.exists():
        video.download(endpoint, token_file, identifier, final["sha256"], original)
    if original.is_symlink() or _hash(original) != final["sha256"]:
        raise ValueError("The local source differs from the finalized recording")
    events = destination / "events.json"
    if not events.is_file():
        return {"state": "partial", "recording": identifier, "original": str(original),
                "reason": "No completed checkpoint timeline. Retain native source and observed prefix."}
    review = destination / "review"
    if review.exists():
        summary = video.read_plan(review / "walkthrough.json", limit=EVIDENCE_BYTES)
        hashes = summary["provenance"]
        if (summary["recording"]["sha256"] != final["sha256"]
                or summary["recording"]["receipt_sha256"] != video.read_plan_with_digest(receipt)[1]
                or hashes["plan_sha256"] != video.read_plan_with_digest(manifest)[1]
                or hashes["events_sha256"] != video.read_plan_with_digest(events, limit=EVIDENCE_BYTES)[1]
                or any(_hash(review / item["file"]) != item["sha256"] for item in summary["assets"])):
            raise ValueError("Existing review files differ from the verified take")
        return {"state": "complete", "recording": identifier, "manifest": str(review / "walkthrough.json"),
                "presentation": summary["verification"].get("presentation", "unassessed")}
    with TemporaryDirectory(dir=destination) as temporary:
        staged = Path(temporary) / "review"
        summary = render(manifest, events, receipt, original, staged)
        staged.rename(review)
    return {"state": "complete", "recording": identifier, "manifest": str(review / "walkthrough.json"),
            "presentation": summary["verification"]["presentation"]}
