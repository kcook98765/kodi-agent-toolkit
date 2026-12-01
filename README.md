# Kodi Agent Toolkit

Use the Kodi Agent Toolkit to find and review add-on source, check Kodi API
compatibility, or give a coding agent reusable Kodi development instructions.
Start with the standalone tools. Add native testing or media workflows as needed.

**Kodi Forum:** [Kodi Lab development discussion](https://forum.kodi.tv/showthread.php?tid=388999) for Toolkit questions, feedback and shared development background.
Use [GitHub Issues](https://github.com/kcook98765/kodi-agent-toolkit/issues) for reproducible defects and Toolkit development tracking.

## Releases and source

The published beta is [v0.1.0-beta.1](https://github.com/kcook98765/kodi-agent-toolkit/releases/tag/v0.1.0-beta.1)
(Python package version `0.1.0b1`). GitHub provides source archives and
[tagged setup instructions](https://github.com/kcook98765/kodi-agent-toolkit/blob/v0.1.0-beta.1/README.md).
The moving `main` branch identifies as development version `0.1.0b2`.
Its beta.2 release is a draft. The guides below describe current source.
[Published beta release notes](https://github.com/kcook98765/kodi-agent-toolkit/blob/v0.1.0-beta.1/docs/release-notes-v0.1.0-beta.1.md)

## Choose what to use

| Task | What you need |
| --- | --- |
| **Discover and review source** | Toolkit source and the Python 3.12 standard library. |
| **Run full static validation** | A Python 3.12 venv, the matching locked dependencies (including Kodi stubs, mypy and the official checker), and an acquired Kodi index cache. [Linux and native Windows setup](docs/installation.md) |
| **Use portable agent skills** | Read the Markdown directly or copy selected skills and accompanying references into a compatible agent. [Use the skills](docs/skills.md) |
| **Use OpenCode presets** | Optional presets for standalone or managed workflows. Configure your own OpenCode model/provider. [OpenCode and compatible agents](docs/opencode-agents.md) |
| **Run managed native tests** | A configured Kodi Lab, one acquired runtime and an authorized MCP client. Use optional Toolkit skills or its CLI for the documented ZIP transfer. [Managed workflow](docs/development-workflow.md) · [Integration smoke test](docs/integration-smoke.md) |
| **Prepare media or publication materials** | Python and local media or verified Lab exports. Video composition adds FFmpeg/ffprobe. Screenshot processing and media publication packages use Pillow. [Media preparation](docs/media.md) · [Publication preparation](docs/publication.md) |

## Quick start on your own computer

To explore current development source with the standard library, clone `main`
and run discovery from the Toolkit root:

```sh
git clone https://github.com/kcook98765/kodi-agent-toolkit.git
cd kodi-agent-toolkit
PYTHONPATH=src python3.12 -m kodi_agent_toolkit.cli discover fixtures/valid
```

On native Windows PowerShell, set `$env:PYTHONPATH = 'src'` and run
`py -3.12 -m kodi_agent_toolkit.cli discover fixtures/valid`. Follow the
[standalone setup](docs/installation.md) for the full static prerequisites.
With that environment active and its indexes ready, validate the sample:

```sh
kodi-toolkit validate fixtures/valid/script.toolkit.sample --branch nexus --cache .local/index-cache
```

Use the directory containing your own `addon.xml` for project validation.
Static validation runs on Linux and native Windows without Kodi Lab, Docker,
WSL2, a running Kodi instance, an AI service or MCP credentials. The default
lock targets Nexus. Use a [matching static lane](docs/stubs.md) for Matrix,
Omega or prerelease Piers. After obtaining the required wheels and index
metadata, validation can run offline.

## Official Kodi repository submission

Static validation runs the [official Kodi checker](https://github.com/xbmc/addon-check)
and preserves its errors and warnings alongside the Toolkit's source, type and
package checks. Treat a pass as submission preflight. Test native behavior on
the Kodi versions and platforms you intend to support, and follow Kodi's own
[submission and review process](https://kodi.wiki/view/Submitting_Add-ons) for
official acceptance. Distribution through
[kcook-lab-repo](https://github.com/kcook98765/kcook-lab-repo) is a separate,
optional process. [Validation stages](docs/validation.md)

## Kodi Lab integration and evidence

[Kodi Lab](https://github.com/kcook98765/kodi-lab) provides managed native
testing, browser viewing and control, scoped authorization, private
workspaces, recovery and capture. The Toolkit works independently for source
development, static checks, agent skills, packaging and local media.
[Setup comparison](https://github.com/kcook98765/kodi-lab/blob/main/docs/DEVELOPMENT-SETUP.md)

The initial beta recorded native deployment and reproduction as **not validated end-to-end**.
The original agent trials scored **2 PASS, 6 PARTIAL, 5 FAIL**. [Trial results](docs/phase6-results.md)

The dated
[November 18 integration record](docs/evaluation.md#2026-11-18-kodi-labopencode-integration-acceptance)
remains PARTIAL, including its tests on Matrix 19.4. Later scoped
[Nexus and Omega workflow checks](docs/evaluation.md#later-managed-workflow-checks)
verified specific managed install and development workflows. Model-driven
review and repair remain experimental. See the [evaluation guide](docs/evaluation.md)
for offline regression commands, historical results and evidence limits, and
[platform qualification](docs/installation.md#optional-dependencies-and-platforms)
for macOS and native Windows agent-execution limits.

Original Toolkit source, skills and fixtures are **MIT**. Installed
dependencies have their own licenses. [Attribution](docs/licensing.md) ·
[Contributing](CONTRIBUTING.md) · [Security reporting](SECURITY.md)
