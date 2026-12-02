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


def install(project: Path, registry: Path, source: Path) -> dict:
    """Create a fresh project and keep writable workspace separate from authority."""
    if sys.platform != "linux":
        raise ValueError("The supervised Walkthroughs install requires Linux and a systemd user manager")
    if project.is_symlink():
        raise ValueError("Choose a physical project path")
    project = project.resolve()
    registry = _operator_path(registry)
    source = _operator_path(source)
    if not re.fullmatch(r"[/A-Za-z0-9 _.-]+", str(project)):
        raise ValueError("Choose a project path without shell or wildcard metacharacters")
    if project.exists() or project.is_symlink():
        raise ValueError("Choose an unused project directory")
    # This dedicated project is intentionally outside any Git checkout. OpenCode
    # 1.19 uses the filesystem root as its worktree in this case.
    git = subprocess.run(["git", "-C", str(project.parent), "rev-parse", "--is-inside-work-tree"],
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
    skills = ("kodi-walkthrough", "kodi-mcp-testing")
    for name in skills:
        if not (source / ".agents/skills" / name / "SKILL.md").is_file():
            raise ValueError("Supply the released Toolkit checkout matching the installed package")
    if not guide.is_file():
        raise ValueError("The released Toolkit guide is required")
    package_root = registry.parent / f".walkthrough-install-{project.name}"
    if package_root.exists() or package_root.is_symlink():
        raise ValueError("Use a fresh operator install directory for this project")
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
    rules["edit"] = edit_rules(project, Path(project.anchor))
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
    project.mkdir(mode=0o700)
    _write_json(project / "opencode.json", template)
    shutil.copyfile(guide, project / "TOOLKIT-GUIDE.md")
    return {"project": str(project), "launcher": str(launcher), "operator_files": str(package_root)}
