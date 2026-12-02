"""Fixed managed GUI adapter for deterministic local walkthrough replay."""

import http.client
import json
from pathlib import Path
from urllib.parse import urlsplit

from . import video
from .walkthrough import capture_binding, replay, validate

MAX_REPLY = 256 * 1024


class ManagedGui:
    def __init__(self, endpoint: str, token_file: Path, generation: str) -> None:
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
        self.connection = connection(url.hostname, url.port, timeout=10)
        self.path = url.path
        self.generation = generation
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream"}
        self.request_id = 0

    def _rpc(self, method: str, params: dict, *, notification: bool = False) -> dict:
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
                data = self._parse(response.read(MAX_REPLY + 1))
                if data.get("id") == self.request_id and isinstance(data.get("result"), dict):
                    return data["result"]
            else:
                remaining = MAX_REPLY
                while remaining > 0 and (line := response.readline(remaining + 1)):
                    remaining -= len(line)
                    if remaining >= 0 and line.startswith(b"data: "):
                        data = self._parse(line[6:])
                        if data.get("id") == self.request_id:
                            if isinstance(data.get("result"), dict):
                                return data["result"]
                            break
        raise ValueError(f"Lab MCP did not return a valid result for {method}")

    @staticmethod
    def _parse(payload: bytes) -> dict:
        if len(payload) > MAX_REPLY:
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

    def _call(self, name: str, **arguments: str) -> dict:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise ValueError(f"Lab refused {name}. Inspect ownership and GUI before retrying")
        return json.loads(result["content"][0]["text"])["result"]

    def gui(self) -> dict[str, str]:
        result = self._call("managed_gui", generation=self.generation)
        return {"window": result["currentwindow"]["label"],
                "focus": result["currentcontrol"]["label"], "skin": result["skin"]["id"]}

    def navigate(self, action: str) -> None:
        self._call("managed_navigate", generation=self.generation, action=action)

    def recording_status(self, recording: str) -> dict:
        return self._call("managed_recording_status", recording=recording)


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
