# Standalone installation and validation

These steps use the moving `main` branch. For the reviewed public beta, use
[the v0.1.0-beta.1 source release](https://github.com/kcook98765/kodi-agent-toolkit/releases/tag/v0.1.0-beta.1)
and its [pinned installation guide](https://github.com/kcook98765/kodi-agent-toolkit/blob/v0.1.0-beta.1/docs/installation.md).

Use Git and Python 3.12 with venv support. Discovery and source review use
Python's standard library. The full static lane uses matching stubs, mypy, the
official add-on checker and a complete Kodi index cache. The reference Nexus
lock installs Kodistubs 20.0.1, mypy 2.4.0 and kodi-addon-checker 0.0.36. Each static lock includes the shared Pillow pin
required by the official checker.
Python 3.12 is the tested tool environment. The package metadata's Python
3.10 floor describes source compatibility. Kodi has its own interpreter.

## Linux

```sh
git clone https://github.com/kcook98765/kodi-agent-toolkit.git
cd kodi-agent-toolkit
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv/bin/python -m pip check
.venv/bin/python scripts/fetch-indexes.py --cache .local/index-cache
.venv/bin/python -m kodi_agent_toolkit.cli discover fixtures/valid
.venv/bin/python -m kodi_agent_toolkit.cli validate fixtures/valid/script.toolkit.sample --branch nexus --cache .local/index-cache > .local/validation.json
.venv/bin/python -m kodi_agent_toolkit.cli report-build fixtures/valid/script.toolkit.sample --validation .local/validation.json --markdown
```

## Native Windows PowerShell

```powershell
git clone https://github.com/kcook98765/kodi-agent-toolkit.git
Set-Location kodi-agent-toolkit
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv\Scripts\python.exe -m pip install --no-build-isolation --no-deps -e .
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe scripts/fetch-indexes.py --cache .local/index-cache
.venv\Scripts\python.exe -m kodi_agent_toolkit.cli discover fixtures/valid
cmd.exe /d /c '.venv\Scripts\python.exe -m kodi_agent_toolkit.cli validate fixtures/valid/script.toolkit.sample --branch nexus --cache .local/index-cache > .local/validation.json'
.venv\Scripts\python.exe -m kodi_agent_toolkit.cli report-build fixtures/valid/script.toolkit.sample --validation .local/validation.json --markdown
```

The Windows example uses `cmd.exe` for byte-preserving redirection of the
JSON report across PowerShell versions. These examples invoke the venv
interpreter directly. If you activate that
venv, the same CLI is available as `kodi-toolkit`. Use the venv interpreter
in your editor for Kodi API completion. Stubs describe signatures only.

## What to expect

Initial dependency and metadata acquisition need network access unless you
bring a trusted complete cache and the required wheels. The explicit index
command fetches ten official indexes. It downloads metadata only. If the
download is interrupted or rate limited, retry or supply a separately trusted
complete cache. Validation runs offline once the prerequisites are present.

The sample should pass all six static stages and retain two official
warnings, for the offline example URL and the Nexus `xbmc.python`
recommendation. To check the failing control, run the same `validate` command
on `fixtures/invalid-api/script.toolkit.sample`. Expect exit 1 and the wrong log
level type at `default.py:7`. The valid sample uses `xbmc.LOGINFO`.
[How static validation works](validation.md)

For your add-on, use the directory containing its `addon.xml`. Quote paths
with spaces. From a nested add-on directory, `discover` uses the nearest
containing add-on and retains the enclosing repository path origin. An
explicit directory argument bounds the scan. A global `.agents` directory
alone is insufficient evidence of a project. Choose a
[separate matching interpreter and lock](stubs.md) for other Kodi releases.
Setting `--branch` selects checker metadata, while the interpreter determines
the available stubs.

## Standalone capabilities

| Capability | Required components |
| --- | --- |
| Add-on discovery and source review | Toolkit source and Python 3.12 standard library. |
| Source validation, Kodi API checks and official repository preflight | Matching static lock, including the stubs, mypy and the official checker. Acquire the official index cache once for offline checks. |
| Portable skills | Read the Markdown or copy selected skill folders and references into a compatible agent. An agent needs its own model and provider. Python is needed only to execute Toolkit commands. |
| Screenshot-only media package | Python and Pillow from `requirements-image.lock` or the static lane. [Screenshot-only command](media.md#prepare-a-screenshot-only-package) |
| Local video composition | Python, FFmpeg and ffprobe. Add the caption filters and font if used, and Pillow for a supplied PNG in a video package. [Video input limits](media.md#compose-a-local-video-package) |
| GitHub screenshot publication package | Python and Pillow, a local media manifest, reviewed derivatives and an explicit destination plan. |
| Kodi forum BBCode | Python, the add-on manifest and release plan. An optional screenshot manifest supplies draft captions without requiring Pillow at draft time. |

Kodi Lab can be added later for managed native testing. The server owns
runtime authorization, lifecycle, native capture, Vault, sample libraries
and recovery. See the [project setup comparison](https://github.com/kcook98765/kodi-lab/blob/main/docs/DEVELOPMENT-SETUP.md).

## Optional dependencies and platforms

- Read or [copy portable skills](skills.md) directly. Python and the locks
  are for executing Toolkit tools.
- A coding agent needs its own provider/model. [OpenCode presets and MCP](opencode-agents.md)
  are optional. Install the matching OpenCode SDK only for the fixture
  adapters or evaluation runner. [Evaluation setup](evaluation.md)
- The Lab ZIP transfer client uses Python's standard library plus an
  authorized endpoint and token. A Lab site, Docker, WSL2, a running Kodi
  and MCP credentials are unnecessary for standalone static validation.
- For image work without the full checker, install Pillow alone with
  `python -m pip install --require-hashes --only-binary=:all: -r requirements-image.lock`
  using your Toolkit venv interpreter. The full static environment already
  includes it. FFmpeg and ffprobe are separate host
  tools for video. [Media setup](media.md)

| Platform | Qualification |
| --- | --- |
| Ubuntu 24.04 | Hosted standalone regressions on native Linux. Original full checker and OpenCode reference trials used Ubuntu 24.04 under WSL2. |
| Native Windows 11 / Python 3.12.3 | Fresh hash-locked install, discovery, review, actual checker/type validation and applicable offline regressions. Some symlink and POSIX cases were skipped. Windows junctions were tested. Native OpenCode execution and cleanup remain unqualified. |
| macOS and other architectures | Platform-specific execution and wheel availability remain unqualified. |

Use a cache path without parent traversal components. Use separate Windows
and Linux venvs. If you use WSL, use Linux paths with
its Linux interpreter. Translate Windows paths with `wslpath` when crossing
into WSL. Native Windows metadata acquisition once returned HTTP 429 and
left no accepted cache. The subsequent run used an explicitly selected
hash-verified snapshot from Ubuntu. See the
[original qualification](phase7-results.md) and
[hosted standalone run](https://github.com/kcook98765/kodi-agent-toolkit/actions/runs/38495360537).
