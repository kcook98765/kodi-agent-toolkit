"""Install an operator-bound Walkthroughs project from the released Toolkit tree."""

from importlib.resources import files
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp

from . import video
from .walkthrough_mcp import _write_json
from .walkthrough_run import REGISTRY_SCHEMA, _targets


def edit_rules(project: Path, worktree: Path) -> dict[str, str]:
    relative = project.relative_to(worktree).as_posix()
    prefix = "" if relative == "." else f"{relative}/"
    return ({"*": "deny"}
            | {f"{prefix}*.{ext}": "allow" for ext in ("json", "txt", "srt", "vtt")}
            | {f"{prefix}*/*": "deny", f"{prefix}opencode.json": "deny",
               f"{prefix}package.json": "deny"})


def _operator_path(value: Path) -> Path:
    path = value.resolve(strict=True)
    if not re.fullmatch(r"[/A-Za-z0-9 _.-]+", str(path)):
        raise ValueError("Choose an operator path without shell or wildcard metacharacters")
    return path


def _replacement_rules(project: Path, template: dict) -> dict[str, str]:
    config = project / "opencode.json"
    if config.is_symlink() or not config.is_file():
        raise ValueError("Replace only an existing dedicated Walkthroughs configuration")
    current = video.read_plan(config)
    try:
        if (current.keys() - (template.keys() | {"mcp", "skills", "plugin"})
                or current["agent"].keys() != template["agent"].keys()
                or any(settings != {"enabled": False} for settings in current.get("mcp", {}).values())):
            raise ValueError("Project has additional OpenCode settings. Review them before replacing the installation")
        rules = current["agent"]["Kodi Walkthrough"]["permission"]["edit"]
        prefix = project.relative_to(project.anchor).as_posix() + "/"
        return {key: "deny" for key, value in rules.items() if value == "deny"
                and key.startswith(prefix)
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,75}\.(json|txt|srt|vtt)", key[len(prefix):])}
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError("Replace only an existing dedicated Walkthroughs configuration") from error


def install(project: Path, registry: Path, source: Path, *, replace: bool = False) -> dict:
    """Install or replace only the dedicated project role and its Toolkit guide."""
    if sys.platform != "linux":
        raise ValueError("The supervised Walkthroughs install requires Linux and a systemd user manager")
    if project.is_symlink():
        raise ValueError("Choose a physical project path")
    project = project.resolve()
    registry = _operator_path(registry)
    source = _operator_path(source)
    if not re.fullmatch(r"[/A-Za-z0-9 _.-]+", str(project)):
        raise ValueError("Choose a project path without shell or wildcard metacharacters")
    if replace and not project.is_dir():
        raise ValueError("Choose the existing dedicated Walkthroughs directory")
    if not replace and project.exists():
        raise ValueError("Choose an unused project directory")
    # This dedicated project is intentionally outside any Git checkout. OpenCode
    # 1.19 uses the filesystem root as its worktree in this case.
    git = subprocess.run(["git", "-C", str(project if replace else project.parent), "rev-parse", "--is-inside-work-tree"],
                         capture_output=True, text=True, timeout=5)
    if git.returncode == 0:
        raise ValueError("Choose a dedicated Walkthroughs directory outside Git repositories")
    if registry.is_relative_to(project) or registry.parent.is_relative_to(project):
        raise ValueError("Place the operator registry outside the authoring project")
    if registry.parent.stat().st_mode & 0o077 or registry.stat().st_mode & 0o077:
        raise ValueError("Keep the registry and its directory private to the operator")
    _targets(registry)
    if video.read_plan(registry)["schema"] != REGISTRY_SCHEMA:
        raise ValueError("Use the assigned-site registry documented by Toolkit")
    template = json.loads((source / "examples/opencode/walkthrough.json").read_bytes())
    guide = source / "docs/walkthrough.md"
    existing_guide = project / "TOOLKIT-GUIDE.md"
    protected = _replacement_rules(project, template) if replace else {}
    if replace and (existing_guide.is_symlink() or (existing_guide.exists() and not existing_guide.is_file())):
        raise ValueError("The project guide must be a regular file")
    skills = ("kodi-walkthrough", "kodi-mcp-testing")
    for name in skills:
        if not (source / ".agents/skills" / name / "SKILL.md").is_file():
            raise ValueError("Supply the released Toolkit checkout matching the installed package")
    if not guide.is_file():
        raise ValueError("The released Toolkit guide is required")
    package_root = registry.parent / f".walkthrough-install-{project.name}"
    if replace:
        package_root = Path(mkdtemp(prefix=package_root.name + "-", dir=registry.parent))
    elif package_root.exists() or package_root.is_symlink():
        raise ValueError("Use a fresh operator install directory for this project")
    else:
        package_root.mkdir(mode=0o700)
    skills_root = package_root / "skills"
    for name in skills:
        shutil.copytree(source / ".agents/skills" / name, skills_root / name)
    guard = package_root / "walkthrough-editor.mjs"
    guard.write_bytes(files("kodi_agent_toolkit").joinpath("walkthrough_editor.mjs").read_bytes())
    guard.chmod(0o600)
    launcher = package_root / "kodi-walkthrough"
    arguments = ("/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LC_ALL=C.UTF-8",
                 sys.executable, "-I", "-m", "kodi_agent_toolkit.walkthrough_launcher",
                 "--project", str(project), "--registry", str(registry), "--supervised", "--")
    launcher.write_text("#!/bin/sh\nexec " + shlex.join(arguments) + ' "$@"\n', encoding="utf-8")
    launcher.chmod(0o700)
    role = template["agent"]["Kodi Walkthrough"]
    role["prompt"] += f' Use the operator-bound launcher "{launcher}" for all walkthrough commands.'
    rules = role["permission"]
    rules["edit"] = edit_rules(project, Path(project.anchor)) | protected
    rules["external_directory"] = {"*": "deny", f"{skills_root}/**": "allow"}
    shell_launcher = shlex.quote(str(launcher))
    rules["bash"] = {"*": "deny", f"{shell_launcher} environments": "allow"} | {
        f"{shell_launcher} {verb} *": "allow"
        for verb in ("explore", "start", "status", "cancel", "recover", "deliver")
    }
    # The role itself ignores all other tools. This also disconnects the
    # Toolkit's conventional inherited Kodi Lab connection names.
    template["mcp"] = {name: {"enabled": False}
                       for name in ("kodi", "kodi_lab", "kodi_lab_dev", "kodi_lab_external_dev", "kodi_lab_production")}
    template["skills"] = {"paths": [str(skills_root)]}
    template["plugin"] = [guard.as_uri()]
    result = {"project": str(project), "launcher": str(launcher), "operator_files": str(package_root)}
    if not replace:
        project.mkdir(mode=0o700)
        _write_json(project / "opencode.json", template)
        shutil.copyfile(guide, existing_guide)
        return result

    backup = package_root / "previous-install"
    backup.mkdir(mode=0o700)
    config = project / "opencode.json"
    shutil.copy2(config, backup / config.name)
    had_guide = existing_guide.is_file()
    if had_guide:
        shutil.copy2(existing_guide, backup / existing_guide.name)
    with TemporaryDirectory(dir=project) as stage:
        staged = Path(stage)
        _write_json(staged / config.name, template)
        staged_guide = staged / existing_guide.name
        shutil.copyfile(guide, staged_guide)
        staged_guide.replace(existing_guide)
        try:
            (staged / config.name).replace(config)
        except OSError:
            if had_guide:
                shutil.copy2(backup / existing_guide.name, staged_guide)
                staged_guide.replace(existing_guide)
            else:
                existing_guide.unlink()
            raise
    return {**result, "previous_install": str(backup)}
