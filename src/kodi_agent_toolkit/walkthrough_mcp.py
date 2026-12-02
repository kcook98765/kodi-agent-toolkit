"""Fixed managed GUI adapter for deterministic local walkthrough replay."""

import base64
import http.client
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import video
from .walkthrough import capture_binding, replay, validate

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


def capture_replay(manifest: Path, endpoint: str, token_file: Path, destination: Path,
                   preset: str, seconds: int) -> dict:
    """Drive one previously rehearsed take on still-owned Kodi and retain its original."""
    from .walkthrough import render

    limits = {"demonstration": 1800, "hd-demonstration": 600}
    if preset not in limits or not 1 <= seconds <= limits[preset]:
        raise ValueError("Choose a duration within the selected Lab recording preset’s limit")
    plan = validate(video.read_plan(manifest))
    if any("actions" not in step for step in plan["steps"]):
        raise ValueError("Capture replay requires fixed actions for every checkpoint")
    generation = plan["environment"]["generation"]
    verified = verify_environment(manifest, endpoint, token_file)
    destination.mkdir(mode=0o700)
    gui = ManagedGui(endpoint, token_file, generation)
    try:
        gui.connect()
        observed = gui.gui()
        if any(observed.get(key) != value for key, value in plan["start"].items()):
            raise ValueError("Walkthrough starting GUI state did not match")
        start = gui._call("managed_recording_start", generation=generation,
                          preset=preset, seconds=str(seconds))
        identifier = start["recording"]
        try:
            _write_json(destination / "start.json", start)
            state = _wait_recording(gui, identifier, "recording")
            binding = capture_binding(state, plan, "recording")
            events: list[dict] = []
            replay(plan, gui.gui, gui.navigate, anchor=binding["started_at"],
                   on_checkpoint=events.append)
            _write_json(destination / "events.json", {**binding, "events": events})
        finally:
            gui._call("managed_recording_stop", recording=identifier)
            final = _wait_recording(gui, identifier, "ready")
            _write_json(destination / "receipt.json", final)
    finally:
        gui.connection.close()
    original = destination / "original.mp4"
    video.download(endpoint, token_file, identifier, final["sha256"], original)
    rendered = render(manifest, destination / "events.json", destination / "receipt.json",
                      original, destination / "review")
    return {"environment": verified, "recording": identifier, "manifest": rendered["manifest"]}
