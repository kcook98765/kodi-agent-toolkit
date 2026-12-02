"""Select and run a walkthrough on an operator-assigned isolated Lab slot."""

from contextlib import contextmanager
from collections.abc import Callable
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from . import video
from .walkthrough import ACTIONS, _wait_gui, recording_settings, replay, validate
from .walkthrough_pacing import check_holds
from .walkthrough_mcp import (
    ManagedGui, _write_json, capture_replay, collect_capture, defer_stop_signal,
    verify_environment, verify_live_environment,
)

REGISTRY_SCHEMA = "kodi-toolkit-walkthrough-sites-v1"


def _targets(path: Path) -> list[dict]:
    registry = video.read_plan(path)
    if registry.get("schema") != REGISTRY_SCHEMA or not isinstance(registry.get("targets"), list):
        raise ValueError("Use an operator-maintained walkthrough site registry")
    targets = registry["targets"]
    if any(target.get("isolated") is not True or not target.get("baseline")
           or not target.get("name") for target in targets):
        raise ValueError("Register only assigned isolated slots with a reviewed reset baseline")
    return targets


def environments(path: Path) -> list[dict]:
    """Describe the available environments without exposing connection settings."""
    return [{"name": target["name"], "environment": target["environment"]}
            for target in _targets(path)]


def named_target(registry: Path, name: str) -> dict:
    matches = [target for target in _targets(registry) if target["name"] == name]
    if len(matches) != 1:
        raise ValueError("Choose one site name from the approved environment inventory")
    return matches[0]


def require_capacity(target: dict) -> None:
    """Read the operator's bounded capacity adapter before touching a Lab slot."""
    command = target.get("capacity_probe")
    if (not isinstance(command, list) or not command
            or any(not isinstance(arg, str) or not arg for arg in command)
            or not Path(command[0]).is_absolute()):
        raise ValueError("Configure the assigned site's recording capacity probe before running a walkthrough")
    try:
        reply = subprocess.run(command, capture_output=True, timeout=15, check=True)
        result = json.loads(reply.stdout) if len(reply.stdout) <= 4096 else None
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise ValueError("Cannot verify recording capacity. Ask the site operator to check Storage & Maintenance") from error
    if not isinstance(result, dict) or set(result) != {"available", "blocked"}:
        raise ValueError("Invalid capacity probe response. Ask the site operator to check Storage & Maintenance")
    available, blocked = result["available"], result["blocked"]
    if type(available) is not int or not 0 <= available <= 32 or not (
        blocked is None or isinstance(blocked, str)
    ):
        raise ValueError("Invalid recording capacity inventory")
    if blocked == "managed_recording_busy":
        raise ValueError("The assigned Lab has an active recording. Try again after it finishes")
    if blocked == "managed_recording_storage_limit":
        raise ValueError("Lab recording storage is below its free-space reserve. Ask the site operator to check Storage & Maintenance")
    if not available or blocked == "managed_recording_artifact_limit":
        raise ValueError("The assigned Lab has no free recording slot. Ask the site operator to review existing recordings in Storage & Maintenance")
    if blocked is not None:
        raise ValueError("Lab recording capacity is blocked. Ask the site operator to check Storage & Maintenance")


def _package_identities(environment: dict) -> set[tuple[str, str, str | None]]:
    return {(item["id"], item["version"], item.get("sha256")) for item in environment["addons"]}


def select(path: Path, environment: dict) -> dict:
    matches = []
    for candidate in _targets(path):
        available = candidate["environment"]
        if (all(available.get(key) == environment.get(key)
                for key in ("generation", "kodi_version", "runtime", "library", "library_pack"))
                and all(available["skin"].get(key) == environment["skin"].get(key) for key in ("id", "version", "sha256"))
                and _package_identities(available) == _package_identities(environment)
                and (not environment.get("baseline") or environment["baseline"] == candidate["baseline"])):
            matches.append(candidate)
    if len(matches) != 1:
        raise ValueError("Exactly one approved slot must match the Kodi runtime, packages, library and baseline. "
                         "Review compatibility before qualifying a changed environment")
    return matches[0]


def resolved_plan(manifest: Path, registry: Path) -> dict:
    plan = video.read_plan(manifest)
    environment = plan.get("environment")
    if isinstance(environment, dict) and environment.keys() == {"site"}:
        target = named_target(registry, environment["site"])
        plan["environment"] = {**target["environment"], "baseline": target["baseline"]}
    validate(plan)
    return plan


def run(manifest: Path, registry: Path, destination: Path, preset: str | None, seconds: int | None,
        *, stage: Callable[[str], None] = lambda _: None) -> dict:
    plan = resolved_plan(manifest, registry)
    check_holds(plan)
    settings = recording_settings(plan, preset, seconds)
    plan["recording_settings"] = settings
    with TemporaryDirectory(dir=destination.parent) as temporary:
        resolved = Path(temporary) / "resolved-plan.json"
        _write_json(resolved, plan)
        return _run_resolved(resolved, registry, destination, settings["preset"], settings["seconds"], stage=stage)


def recover(destination: Path, registry: Path) -> dict:
    plan = validate(video.read_plan(destination / "resolved-plan.json"))
    target = select(registry, plan["environment"])
    return collect_capture(destination, target["endpoint"], registry.parent / target["token_file"])


def _run_resolved(manifest: Path, registry: Path, destination: Path, preset: str, seconds: int,
                  *, stage: Callable[[str], None] = lambda _: None) -> dict:
    plan = validate(video.read_plan(manifest))
    if any("actions" not in step for step in plan["steps"]):
        raise ValueError("Unattended capture needs a fully checked action plan")
    environment = plan["environment"]
    target = select(registry, environment)
    generation = environment["generation"]
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose an unused take directory")
    display = "1280x720" if preset == "hd-demonstration" else "640x360"
    started = monotonic()
    stage("preparing")
    with assigned_slot(registry, target, generation) as gui:
        def restore() -> None:
            restore_slot(gui, target, display)
            verify_environment(manifest, target["endpoint"], registry.parent / target["token_file"])
            if addon := plan.get("start_addon"):
                gui._call("managed_addon_launch", generation=generation, addon=addon)
            _wait_gui(gui.gui, plan["start"], "initial GUI", timeout=12)

        restore()
        prepared = monotonic()
        stage("rehearsing")
        replay(plan, gui.gui, gui.navigate)
        rehearsed = monotonic()
        stage("resetting")
        gui._call("managed_stop", generation=generation)
        restore()
        reset = monotonic()
        require_capacity(target)
        stage("recording")
        result = capture_replay(manifest, target["endpoint"], registry.parent / target["token_file"],
                                destination, preset, seconds, render_take=False)
        recorded = monotonic()
    released = monotonic()
    stage("processing")
    result.update(recover(destination, registry))
    result["preparation"] = {"site": target["name"], "baseline": target["baseline"]}
    result["seconds"] = {"prepare": round(prepared - started, 2),
                         "rehearse": round(rehearsed - prepared, 2),
                         "reset": round(reset - rehearsed, 2),
                         "record": round(recorded - reset, 2),
                         "stop_and_release": round(released - recorded, 2),
                         "export_and_process": round(monotonic() - released, 2),
                         "total": round(monotonic() - started, 2)}
    from .walkthrough_archive import publish_if_configured

    return publish_if_configured(destination, registry, result)


@contextmanager
def assigned_slot(registry: Path, target: dict, generation: str):
    endpoint = target["endpoint"]
    baseline = target["baseline"]
    marker = registry.parent / (".walkthrough-" + sha256(endpoint.encode()).hexdigest()[:12])
    with slot_lock(marker):
        yield from _owned_slot(registry, target, generation, endpoint, baseline)


@contextmanager
def slot_lock(marker: Path):
    until = monotonic() + 90
    if os.name != "posix":
        while True:
            try:
                marker.mkdir(mode=0o700)
                break
            except FileExistsError as error:
                if monotonic() >= until:
                    raise ValueError("The assigned walkthrough slot is in use") from error
                sleep(.5)
        try:
            yield
        finally:
            marker.rmdir()
        return
    import fcntl

    fd = os.open(marker.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        while True:
            try:
                if marker.exists():
                    raise BlockingIOError("A prior launcher marker is present")
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as error:
                if monotonic() >= until:
                    raise ValueError("The assigned walkthrough slot is in use") from error
                sleep(.5)
        yield
    finally:
        os.close(fd)


def _owned_slot(registry: Path, target: dict, generation: str, endpoint: str, baseline: str):
    gui = None
    acquired = False
    try:
        require_capacity(target)
        gui = ManagedGui(endpoint, registry.parent / target["token_file"], generation, timeout=125)
        gui.connect()
        state = gui._call("managed_status", generation=generation)
        if state.get("owner") is not None or state.get("state") != "stopped":
            raise ValueError("The assigned walkthrough slot must be stopped and unowned")
        snapshots = gui._call("managed_snapshot_list", include_capacity="true")
        if baseline not in {item["name"] for item in snapshots["snapshots"]}:
            raise ValueError("The designated credential cannot see the reviewed reset baseline")
        with defer_stop_signal():
            gui._call("managed_acquire")
            acquired = True
        yield gui
    finally:
        try:
            if gui is not None and acquired:
                gui.connection.close()
                try:
                    gui._call("managed_stop", generation=generation)
                finally:
                    gui._call("managed_release")
        finally:
            if gui is not None:
                gui.connection.close()


def restore_slot(gui: ManagedGui, target: dict, display: str) -> None:
    with defer_stop_signal():
        gui._call("managed_snapshot_load", generation=gui.generation, name=target["baseline"])
    with defer_stop_signal():
        gui._call("managed_start", generation=gui.generation, display=display)


def explore(registry: Path, site: str, actions: list[str], screenshot: Path | None = None,
            launch: str | None = None, settle_ms: int = 450) -> dict:
    """Run a bounded GUI probe from a reviewed baseline and return observations."""
    if len(actions) > 90 or any(action not in ACTIONS for action in actions):
        raise ValueError("Use up to 90 fixed navigation, context-menu or info actions")
    if not 250 <= settle_ms <= 2500:
        raise ValueError("Use an exploration settle time between 250 and 2500 ms")
    if screenshot is not None and (screenshot.exists() or screenshot.is_symlink()):
        raise ValueError("Choose an unused screenshot path")
    target = named_target(registry, site)
    environment = target["environment"]
    if launch and launch not in {item["id"] for item in environment["addons"]}:
        raise ValueError("Only launch an add-on already in the approved environment")
    with assigned_slot(registry, target, environment["generation"]) as gui:
        restore_slot(gui, target, "1280x720")
        verified = verify_live_environment(gui, environment)
        start = gui.gui()
        if launch:
            gui._call("managed_addon_launch", generation=gui.generation, addon=launch)
            before_launch = start
            until = monotonic() + 12
            while start == before_launch or not start["focus"]:
                if monotonic() >= until:
                    raise ValueError("Native GUI did not expose a focused surface after launch")
                sleep(.25)
                start = gui.gui()
            sleep(.75)
            start = gui.gui()
        observations = []
        for index, action in enumerate(actions, 1):
            gui.navigate(action)
            sleep(settle_ms / 1000)
            observations.append({"index": index, "action": action, **gui.gui()})
        if screenshot is not None:
            gui.screen(screenshot)
    return {"verified_environment": verified, "start": start, "actions": observations,
            "screenshot": str(screenshot) if screenshot else None, "slot_released": True}
