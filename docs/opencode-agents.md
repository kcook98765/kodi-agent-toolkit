# OpenCode roles for standalone and managed Kodi development

Start with `kodi-develop` for local source and validation. Install OpenCode
and configure your model/provider. Copy the needed [skills and references](skills.md)
into the project's supported skill path. Add the `kodi-develop` entry from
[agents.json](../examples/opencode/agents.json) to private project
configuration and select that role. Install the matching
[static tools and index cache](installation.md) when the agent will execute
checks. This role uses the CLI directly. The
[standalone fixture preset](../examples/opencode/standalone.json) is for the
optional evaluation adapters. Other agents can use the portable skills and
CLI through their own configuration.

The presets were exercised with OpenCode 1.19.3. Check your client's
configuration format, effective permissions and available model before use.

| Agent | Use | Connection |
| --- | --- | --- |
| `kodi-managed-lab` | Opt-in disposable managed development, installation, deployment and snapshots | `kodi_lab_dev`, credential with Trusted Managed Lab |
| `Kodi Walkthrough` | Produce private captioned Kodi GUI walkthroughs | Dedicated `kodi_lab_walkthrough` connection |
| `kodi-develop` | Local source and static validation | None |
| `kodi-inspect` | External status, diagnostics, UI, logs and authorized screenshots | `kodi_lab`, narrowly scoped inspection credential |
| `kodi-support` | External structured diagnostics and logs | `kodi_lab`, narrowly scoped inspection credential |
| `kodi-external-develop` | Registered external development with per-target grants | `kodi_lab_external_dev`, authorized development credential |

## Connect to managed Kodi Lab

1. Have the Lab administrator acquire one reviewed runtime and grant a private
   client **Trusted Managed Lab**. Keep its bearer token private. The role can
   prepare a working profile through MCP after acquiring ownership.
2. Add the role from [trusted-managed-lab.json](../examples/opencode/trusted-managed-lab.json)
   and the `kodi_lab_dev` entry from
   [connections.example.json](../examples/opencode/connections.example.json)
   to your project config. Enable that entry. Set `KODI_LAB_MANAGED_URL` to the
   full configured endpoint, usually `http://127.0.0.1:18100/mcp`, and supply
   `KODI_LAB_MANAGED_TOKEN` through private configuration. The example uses
   the 1.19.3 remote MCP configuration with a bearer header.
3. Run `opencode debug skill --pure`, `opencode debug agent kodi-managed-lab --pure`
   and `opencode mcp list --pure` in the project. Verify authenticated
   `tools/list` on the selected connection. Run the intended role and give
   it a normal prompt naming the add-on and generation.

Copy only the roles and connections you intend to use. Use separate
connections for external inspection and external development. Treat
expanded debug configuration as private. Managed tool permissions use
the `kodi_lab_dev_` prefix. Client permission and server authorization
both apply. Keep actual model/provider settings and private project tokens
outside version control. For disposable qualification use separate project,
config and session directories.
[Installed managed-v2 contract](../.agents/skills/kodi-mcp-testing/references/current-contract.md)

OpenCode shell policy remains operator-controlled. Use a bounded local packaging or validation command for the known project, and use authenticated MCP for native operations. Active global tool rules may merge into a project overlay. Verify the effective profile and connection before live use. Git, credentials, publication, external navigation and profile replacement require their own task authority.

For a credential-assisted task, load `kodi-mcp-testing` and read its [credential workflow](../.agents/skills/kodi-mcp-testing/references/credentials.md). Check that discovery and the effective role allow `managed_credential_list` and `managed_credential_apply`. Verify the exact alias and destination with the owner. The existing Trusted Managed Lab role alone does not grant use of an alias.

Use [the smoke recipe](integration-smoke.md) to check actual model tool choices and runtime results. A connected server and discovered skill only establish setup. Retain private tool observations and report failed or untested steps.

For a disposable qualification run, hand off the exact run ID, site, observed
result, Stop and release outcomes, and verified private evidence to the run
owner. The run owner owns infrastructure closeout. Leave retained profiles,
unique source, unrelated OpenCode sessions, and operator configuration under
their existing ownership. The same handoff applies after failures and
cancellations. [Qualification closeout](integration-smoke.md#handoff-to-the-qualification-run-owner)

## Check an installed role

Run the readiness command as the OpenCode service user against its local HTTP
listener. Set the project to the directory in which the role will run and the
skills root to the reviewed installation that should supply its skills.

```sh
kodi-toolkit opencode-readiness \
  --project /path/to/project \
  --skills-root /path/to/toolkit/.agents/skills \
  --role kodi-develop \
  --skill kodi-version-compatibility \
  --skill kodi-addon-validation
```

Authenticated local servers use the existing `OPENCODE_SERVER_USERNAME` and
`OPENCODE_SERVER_PASSWORD` environment variables. The command reads the effective
skill discovery and role for that project. For a managed role, also provide
`--managed-connection kodi_lab_dev` and, for each required tool, `--managed-tool
TOOL` using the Lab name such as `managed_gui`. Pass `--mcp-catalog` pointing to a
fresh JSON `tools/list` result captured with the same Lab connection and
credential. The check compares the named capability, current connection status
and the exact prefixed OpenCode permission. Keep the catalog private.

If discovery resolves to an old installation, correct the selected
`skills.paths` or project installation. If loading or a linked reference is
denied, review the exact skill name and reference directory in the intended
role. Rerun the check and verify an actual skill load, reference read and any
required MCP call in a new session.

## Kodi Walkthrough

Install the selectable role and portable skill using the [walkthrough guide](walkthrough.md).
