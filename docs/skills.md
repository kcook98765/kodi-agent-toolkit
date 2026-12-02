# Installing portable skills

Read the source-development skills directly or copy them into an agent
project. Reading and loading the skills uses no Toolkit Python tools.
Install the CLI when you want to execute validation or source analysis.

Choose a project-local location supported by your agent and copy each chosen skill directory with its references. The portable format is one `SKILL.md` with name/description frontmatter plus optional supporting files. OpenCode supports `.agents/skills/NAME/SKILL.md`; other compatible agents may use a different location.

From the toolkit root, with an existing add-on project directory:

```sh
mkdir -p /path/to/addon-project/.agents/skills
cp -R .agents/skills/kodi-addon-validation /path/to/addon-project/.agents/skills/
cd /path/to/addon-project
opencode debug skill --pure
```

PowerShell equivalent (replace the placeholder with your project):

```powershell
$addonProject = 'C:\path\to\addon-project'
New-Item -ItemType Directory -Force -Path (Join-Path $addonProject '.agents\skills')
Copy-Item -Recurse -LiteralPath '.agents\skills\kodi-addon-validation' -Destination (Join-Path $addonProject '.agents\skills')
Set-Location $addonProject
opencode debug skill --pure
```

Inspect existing skill directories before copying to avoid overwriting your changes. Ask the agent to load the chosen skill explicitly. Provide the add-on directory, Kodi target, trusted toolkit Python/CLI path, and an existing metadata cache for validation. If the agent cannot call the toolkit, run the CLI yourself and provide its actual results.

When the agent's working directory differs from the add-on directory, record both and the actual installed skill location. Resolve references relative to the skill that was loaded; do not assume every add-on contains its own `.agents` copy. For a named project, check known ancestor instruction paths directly and scope recursive discovery to that project. A drive-wide search for every `AGENTS.md` is unnecessary for resolving that project's instructions.

The optional OpenCode adapters use `.opencode/tools` and `.opencode/lib`; they restrict file operations to the receiving project's `fixtures`. They need a separately installed matching `@opencode-ai/plugin` SDK and `KODI_TOOLKIT_PYTHON`, `KODI_TOOLKIT_CLI`, `KODI_TOOLKIT_INDEX_CACHE` pointing to trusted absolute paths. Copying skills alone does not require this SDK. No agent/provider installation is part of standalone quick start.

Qualified discovery/loading: OpenCode 1.19.0 on Ubuntu. Compatible agents can use the format and independent CLI, but compatibility is an expectation rather than an executed qualification. Native Windows OpenCode execution is not qualified.

Reference: [OpenCode Agent Skills](https://opencode.ai/docs/skills/).

When an existing installation uses `skills.paths` to reference a clean toolkit checkout, update that reviewed source rather than installing duplicate copies. Back up changed skill/reference files with permissions and hashes; preserve local modifications and the existing config. Recheck discovery and actual loading from every normal working directory. OpenCode 1.19.3 discovery on Claw was separately checked in the [workflow refresh](development-workflow.md); earlier reference-agent results remain historical.

The `kodi-addon-demonstration` and `kodi-development-recording` directories
use this same installation mechanism. Both use the managed Lab recording
tools and local Toolkit video commands. See the [recording guide](recording.md)
for prerequisites, privacy boundaries and example prompts.

For captioned walkthroughs on disposable Kodi, use [kodi-walkthrough](walkthrough.md).
