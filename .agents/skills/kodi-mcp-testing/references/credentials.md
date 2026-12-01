# Apply a stored credential to managed Kodi

Ask for a credential alias and the authorized managed generation. If approval
is missing, ask the owner to select the exact client, active MCP credential,
managed profile and installed consumer in **Advanced → Credential Vault**.
The supported Aura OMDb destination is `script.skin.info.service` setting
`omdb_api_key`. If the installed Lab Vault lists the corresponding
destination, the same consumer can receive a TMDb credential at
`tmdb_api_key`. Review and approve each setting separately. Enable or disable
the add-on's custom TMDb key switch through its supported native settings.
Ordinary Kodi library scraping uses the native scraper's provider workflow.
Install and review the intended consumer code before approval.

1. Discover `managed_credential_list` and `managed_credential_apply` on the
   authenticated managed connection. Call the list tool with the intended
   `generation`. An empty result means this client and current installed
   profile have no eligible approvals.
2. Acquire the intended managed profile. Pass exactly `alias`, `addon`,
   `setting` and `generation` from the approved destination to the apply tool.
   Do not supply an API key. A `verified` response confirms the setting was
   observed on disk. Verify the add-on behavior separately. An unconfirmed
   write may already have reached Kodi. Consult the owner before retrying a
   consumed one-use grant.
3. Respect the existing network authorization. Applying a key leaves the
   managed network policy unchanged. A provider test needs separate authority
   to reach the provider. Existing approved offline fixtures can be used for
   local checks.
4. Verify behavior from the normal add-on UI, leaving credential fields closed.
   Do not inspect or copy settings files, private snapshots or profile exports.
   Do not request a value in chat or place one in a tool argument, source file,
   caption, transcript, log or evidence package. Keep originals private, review
   every selected screenshot and recording, and check publication derivatives
   and metadata for sensitive content before sharing.

For an unsupported consumer or server version, request manual owner
configuration. The owner starts the intended managed profile, opens the Web
viewer through a protected connection, stops recording, takes input control,
enters the key in native add-on settings, closes the settings and releases
control. Resume from a safe screen. This workflow also works without a vault.
Kodi may persist the key in readable settings or use it in process memory.
