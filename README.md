# Kodi Agent Toolkit

Use the Kodi Agent Toolkit to find and validate add-on source, check Kodi API
compatibility, or give a coding agent reusable Kodi development instructions.
Start on your own computer and add native runtime integration when you need it.

## Choose what to use

| Start here | What you need |
| --- | --- |
| **Standalone command-line tools** | Python 3.12 and the Toolkit source. Discovery and source review use the standard library. Full static checking adds the matched dependency lock and Kodi index cache. Works without AI or Kodi Lab. [Install on Linux or native Windows](docs/installation.md) |
| **Portable agent skills** | Read the Markdown directly, or copy selected skill folders with their references into a compatible coding agent's skill path. Install Python validation tools only when you want to run the checks. [Use the skills](docs/skills.md) |
| **OpenCode presets or another compatible agent** | Your choice of agent and its model/provider. The OpenCode `kodi-develop` role works on local source. Other compatible agents can use the skills and CLI. [Agent setup](docs/opencode-agents.md) |
| **Managed Kodi Lab development** | A configured Lab with one acquired runtime, authorized MCP credentials and a compatible client. The Toolkit supplies optional skills, presets and ZIP transfer. [Managed workflow](docs/development-workflow.md) · [Integration smoke](docs/integration-smoke.md) |
| **Media and publication** | Local media and Python. Video composition adds FFmpeg/ffprobe. Image processing and publication packages add Pillow. Use your own screenshots or video, or verified Lab exports. [Screenshot-only example](docs/media.md#prepare-a-screenshot-only-package) · [Local video](docs/media.md#compose-a-local-video-package) · [Publication preparation](docs/publication.md) |

## Quick start on your own computer

Clone the source. Run this from the Toolkit root to find the included sample
add-on with Python's standard library:

```sh
git clone https://github.com/kcook98765/kodi-agent-toolkit.git
cd kodi-agent-toolkit
PYTHONPATH=src python3.12 -m kodi_agent_toolkit.cli discover fixtures/valid
```

On native Windows PowerShell, use `$env:PYTHONPATH = 'src'` and
`py -3.12 -m kodi_agent_toolkit.cli discover fixtures/valid`. For a normal
installation and validation, follow the complete
[Linux or Windows setup](docs/installation.md).

With that environment active and its Kodi indexes ready, run the matched
Nexus static checks on the same sample:

```sh
kodi-toolkit validate fixtures/valid/script.toolkit.sample --branch nexus --cache .local/index-cache
```

Replace the sample path with the directory containing your own `addon.xml`.
Static validation runs on Linux and native Windows without Docker, WSL2, a
running Kodi, Kodi Lab, OpenCode or MCP credentials. The default lock targets
Nexus with Kodistubs 20.0.1. Use the
[matching static lane](docs/stubs.md) for Matrix, Omega or prerelease Piers.

## Check a submission to the official Kodi repository

Static validation calls the [official Kodi checker](https://github.com/xbmc/addon-check)
and preserves its errors and warnings alongside the Toolkit's source, type and
package checks. Acquire Kodi's indexes once for a complete cache, then run
the checker through the Toolkit offline. A pass is a submission preflight.
Use Kodi's [submission process](https://kodi.wiki/view/Submitting_Add-ons) for
review and acceptance, and test execution in your target Kodi separately.
[Validation stages and coverage](docs/validation.md)

Kodi Lab supplies managed native testing, the viewer, runtime authorization
and recovery. The Toolkit supplies source development, portable agent
instructions, packaging guidance and local media tools, and can be used
before or without Lab. [Setup comparison and project responsibilities](https://github.com/kcook98765/kodi-lab/blob/main/docs/DEVELOPMENT-SETUP.md)

## Evidence, evaluation, and limitations

The November 18 Claw/OpenCode campaign recorded 509 MCP calls across 38 scenarios and 19 sessions. Native Program iteration covered Matrix 19.4, Nexus 20.5, Omega 21.3 and Piers 22.0 RC2. The campaign was partial. A follow-up verified four corrections with another 32 MCP calls. The [historical evidence and limits](docs/evaluation.md#2026-11-18-kodi-labopencode-integration-acceptance) apply to the recorded versions, workloads and tool catalog. The initial beta recorded runtime deployment and reproduction as "not validated end-to-end." See [beta scope](docs/public-beta.md) for experimental AI review and autonomous repair.

Reports distinguish deterministic errors, independently supported conditional issues, recommendations, and unverified claims. Source anchors do not prove general semantics; `report-build` needs trusted tool records, and source hashes detect staleness rather than forged input.

Run the offline deterministic regression suite and historical scorecard check with:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python evaluation/scorecard.py
.venv/bin/python evaluation/run.py --help
```

Use the Windows venv Python for native Windows. The [evaluation guide](docs/evaluation.md) explains optional model trials and independent judgments. Phase 6 recorded **2 PASS, 6 PARTIAL, 5 FAIL** across 13 agent trials; two bounded API repairs were verified. Passing deterministic tests does not make the model-driven workflows reliable. Raw transcripts remain private; [Phase 6 evidence](docs/phase6-results.md) retains failures and qualification limits. macOS, native Windows agent execution/cleanup, and other Kodi major environments are unqualified.

Original toolkit source, skills, and fixtures are **MIT**. Installed dependencies keep their own licenses; no Kodi binaries or proprietary KodiAI code/prompts are bundled. See [attribution](docs/licensing.md), [contributing](CONTRIBUTING.md), [security reporting](SECURITY.md), and [beta release notes](docs/release-notes-v0.1.0-beta.1.md).
