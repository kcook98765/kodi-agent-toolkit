---
name: kodi-addon-development
description: "Create or repair Kodi Python add-ons using their actual manifest, entry points and target APIs. Use validation for audits and review."
license: MIT
---

Find the actual project and add-on root before reading or editing. Use `kodi-toolkit discover` or, when its exposed schema matches the optional fixture adapter, `kodi_validate` with `operation="discover"` (omit `addon_dir`) to enumerate existing files and manifest entry points; otherwise use the agent's file listing. Use returned project-relative paths. After a missing path, rediscover once; do not guess another filename. Quote paths containing spaces and use paths native to the current Windows/WSL session.

For a named project, check applicable instruction files at its known ancestor paths directly; keep recursive searches inside the relevant project instead of scanning an entire drive or home directory. Resolve installed skill references from the loaded skill's location, which can differ from the add-on and agent working directories.

Before static checks, match the intended release to the project's documented isolated interpreter. Run **that interpreter** with `-m kodi_agent_toolkit.cli stub-lanes`; record executable, Python/platform, exact installed Kodistubs/mypy/checker and qualification/readiness limits. Run validation with the same interpreter and intended `--branch`; the branch never selects stubs. Missing setup means incomplete coverage, not permission to replace another environment. Use version-compatibility for the lane locks and Matrix/Piers limitations. Keep runtime evidence separate.

Read `addon.xml` and its verified declared entry files. Confirm the requested Kodi release: `xbmc.python` alone does not uniquely select it. For manifest/lifecycle/API details or longer test/fix loops read references/development.md; use version-compatibility when release differences matter.

For requested distribution screenshots, read [screenshot artwork](references/screenshots.md). Use the local `screenshot-export` helper with an explicit add-on root and safe relative image path. Only `--update-manifest` authorizes XML changes; a capture visible to the model is not a filesystem asset.

Reproduce a repair with static validation before editing. Preserve behavior, dependencies and intended logging severity; use a verified target symbolic constant, never a guessed number or deleted level. Kodi modules/stubs must not be executed outside Kodi.

For API keys, ask for an approved alias and follow the credential guidance in `kodi-mcp-testing`. Use manual owner entry for unsupported consumers. Keep values out of prompts, tools, source and evidence.

Make one focused correction and rerun affected checks. For authorized native testing, load `kodi-mcp-testing` and use its managed-v2 workflow. Cold installation tests use the native installer. Ordinary source iteration uses the private workspace and direct deployment. Launch and verify fresh behavior independently.

Completion means the original defect was detected, corrected and rechecked. Distinguish failed, passed, skipped and untested stages; retain warnings. File application, launch dispatch and functional runtime acceptance are separate results. Stop after completion. Unless requested otherwise, summarize change, evidence and limits within 150 words. Standalone development needs no Kodi Lab; deployment requires an authorized managed development profile.
