"""Select and run a walkthrough on an operator-assigned isolated Lab slot."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import video
from .walkthrough import _wait_gui, replay, validate
from .walkthrough_mcp import ManagedGui, _write_json, capture_replay, verify_environment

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
        raise ValueError("Exactly one reviewed isolated slot must match the requested environment")
    return matches[0]


def run(manifest: Path, registry: Path, destination: Path, preset: str, seconds: int) -> dict:
    plan = video.read_plan(manifest)
    environment = plan.get("environment")
    if isinstance(environment, dict) and environment.keys() == {"site"}:
        matches = [target for target in _targets(registry) if target["name"] == environment["site"]]
        if len(matches) != 1:
            raise ValueError("Choose one site name from the approved environment inventory")
        target = matches[0]
        plan["environment"] = {**target["environment"], "baseline": target["baseline"]}
        with TemporaryDirectory(dir=destination.parent) as temporary:
            resolved = Path(temporary) / "resolved-plan.json"
            _write_json(resolved, plan)
            result = _run_resolved(resolved, registry, destination, preset, seconds)
        _write_json(destination / "resolved-plan.json", plan)
        return result
    return _run_resolved(manifest, registry, destination, preset, seconds)


def _run_resolved(manifest: Path, registry: Path, destination: Path, preset: str, seconds: int) -> dict:
    limit = {"demonstration": 1800, "hd-demonstration": 600}.get(preset)
    if limit is None or not 1 <= seconds <= limit:
        raise ValueError("Choose a duration within the selected Lab recording preset’s limit")
    plan = validate(video.read_plan(manifest))
    if any("actions" not in step for step in plan["steps"]):
        raise ValueError("Unattended capture needs a fully checked action plan")
    environment = plan["environment"]
    target = select(registry, environment)
    token = registry.parent / target["token_file"]
    endpoint = target["endpoint"]
    baseline = target["baseline"]
    generation = environment["generation"]
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose an unused take directory")
    lock = registry.parent / (".walkthrough-" + sha256(endpoint.encode()).hexdigest()[:12])
    lock.mkdir(mode=0o700)
    gui = None
    acquired = False
    started = False
    try:
        gui = ManagedGui(endpoint, token, generation, timeout=125)
        gui.connect()
        state = gui._call("managed_status", generation=generation)
        if state.get("owner") is not None or state.get("state") != "stopped":
            raise ValueError("The assigned walkthrough slot must be stopped and unowned")
        snapshots = gui._call("managed_snapshot_list", include_capacity="true")
        if baseline not in {item["name"] for item in snapshots["snapshots"]}:
            raise ValueError("The designated credential cannot see the reviewed reset baseline")
        gui._call("managed_acquire")
        acquired = True
        display = "1280x720" if preset == "hd-demonstration" else "640x360"

        def restore() -> None:
            gui._call("managed_snapshot_load", generation=generation, name=baseline)
            gui._call("managed_start", generation=generation, display=display)
            _wait_gui(gui.gui, plan["start"], "initial GUI", timeout=12)

        started = True
        restore()
        verify_environment(manifest, endpoint, token)
        replay(plan, gui.gui, gui.navigate)
        gui._call("managed_stop", generation=generation)
        restore()
        result = capture_replay(manifest, endpoint, token, destination, preset, seconds)
        result["preparation"] = {"site": target["name"], "baseline": baseline}
        return result
    finally:
        try:
            if gui is not None and acquired:
                try:
                    if started:
                        gui._call("managed_stop", generation=generation)
                finally:
                    gui._call("managed_release")
        finally:
            if gui is not None:
                gui.connection.close()
            lock.rmdir()
