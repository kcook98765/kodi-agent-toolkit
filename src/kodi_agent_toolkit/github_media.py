"""Create an approved screenshot-only commit in an existing local Git repository."""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from . import publication as pub


def _git(
    repo: Path, *args: str, data: bytes | None = None, index: Path | None = None
) -> bytes:
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    completed = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(repo),
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=60,
        env=env,
        check=False,
    )
    if completed.returncode:
        raise ValueError(f"Git rejected {args[0]}")
    return completed.stdout


def _branch(value: object) -> str:
    return pub._match(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", value)


def create_commit(
    package: Path, approval_path: Path, checkout: Path, *, simulate: bool = False
) -> dict:
    manifest, digest = pub.read_sealed(package / "publication.json")
    approval, _ = pub.read_sealed(approval_path)
    if manifest["schema"] != "kodi-toolkit-github-publication-v1":
        raise ValueError("Expected a GitHub screenshot package")
    repo = pub._match(pub.GITHUB, manifest["repository"])
    base = pub._match(pub.COMMIT, manifest["base_revision"])
    branch = _branch(manifest["base_branch"])
    workflow = pub._match(r"pull-request|direct-commit", manifest["workflow"])
    if approval != {
        "mode": "simulated-github-commit" if simulate else "github-commit",
        "manifest_sha256": digest,
        "repository": repo,
        "workflow": workflow,
        "base_branch": branch,
        "base_revision": base,
    }:
        raise ValueError(
            "Approval must bind the repository, base, workflow and sealed package"
        )
    origin = _git(checkout, "remote", "get-url", "origin").decode().strip()
    if simulate:
        if not Path(origin).is_absolute() or not Path(origin).is_dir():
            raise ValueError("Simulation requires an isolated local origin")
    elif origin not in {
        f"https://github.com/{repo}.git",
        f"https://github.com/{repo}",
        f"git@github.com:{repo}.git",
        f"ssh://git@github.com/{repo}.git",
    }:
        raise ValueError("Local origin does not match the approved GitHub repository")
    push_urls = (
        _git(checkout, "remote", "get-url", "--push", "--all", "origin")
        .decode()
        .splitlines()
    )
    if push_urls != [origin]:
        raise ValueError(
            "The local origin push URL differs from its reviewed fetch URL"
        )
    observed = _git(
        checkout, "rev-parse", "--verify", f"refs/remotes/origin/{branch}^{{commit}}"
    )
    if observed.decode().strip() != base:
        raise ValueError("The fetched base differs from the approved revision")
    files = manifest["files"]
    if not isinstance(files, list) or not 1 <= len(files) <= 12:
        raise ValueError("Expected one to twelve reviewed screenshots")
    assets = {}
    for item in files:
        name = pub._match(rf"{pub.SAFE_PATH}\.png", item["file"])
        path = pub._match(
            rf"(?:{pub.SAFE_PATH}/)+{pub.SAFE_PATH}\.png", item["destination"]
        )
        if (
            path.rsplit("/", 1)[-1] != name
            or path in assets
            or item["kind"] not in pub.IMAGE_KINDS
        ):
            raise ValueError("Invalid or repeated screenshot destination")
        assets[path] = pub._bytes(package / name, item, 16 * 1024**2)
    existing = {
        os.fsdecode(path)
        for path in _git(checkout, "ls-tree", "-rz", "--name-only", base).split(b"\0")
        if path
    }
    if any(
        any(
            path == old or path.startswith(old + "/") or old.startswith(path + "/")
            for old in existing
        )
        for path in assets
    ):
        raise ValueError("Screenshot destination overlaps existing repository content")
    with tempfile.TemporaryDirectory() as scratch:
        index = Path(scratch) / "index"
        _git(checkout, "read-tree", base, index=index)
        for path, content in assets.items():
            blob = (
                _git(checkout, "hash-object", "-w", "--stdin", data=content)
                .decode()
                .strip()
            )
            _git(
                checkout,
                "update-index",
                "--add",
                "--cacheinfo",
                "100644",
                blob,
                path,
                index=index,
            )
        tree = _git(checkout, "write-tree", index=index).decode().strip()
    commit = (
        _git(
            checkout,
            "commit-tree",
            tree,
            "-p",
            base,
            "-m",
            "Add reviewed Kodi demonstration screenshots",
        )
        .decode()
        .strip()
    )
    changed = _git(
        checkout, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", base, commit
    )
    if {os.fsdecode(path) for path in changed.split(b"\0") if path} != set(assets):
        raise ValueError("The generated commit contains unexpected paths")
    for path, content in assets.items():
        if _git(checkout, "cat-file", "blob", f"{commit}:{path}") != content:
            raise ValueError("The generated commit differs from the reviewed media")
    return {
        **approval,
        "commit": commit,
        "files": [
            {
                **item,
                "url": f"https://raw.githubusercontent.com/{repo}/{commit}/{item['destination']}",
            }
            for item in files
        ],
    }


def cli(args: argparse.Namespace) -> dict:
    result = create_commit(
        args.package, args.approval, args.checkout, simulate=args.simulate
    )
    pub._write(args.receipt, pub._json(result))
    return result
