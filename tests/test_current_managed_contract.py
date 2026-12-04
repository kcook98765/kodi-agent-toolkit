"""Compare managed application documentation with the explicit client allowlist."""
import json
from pathlib import Path
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / ".agents/skills/kodi-mcp-testing/references"
EXAMPLES = ROOT / "examples/opencode"


class ManagedContractTests(unittest.TestCase):
    def test_all_managed_tools_use_an_explicit_prefix_and_no_external_authority(self):
        contract = (REF / "current-contract.md").read_text()
        documented = set(re.findall(r"^\| `(managed_[a-z_]+)` \|", contract, re.M))
        preset = json.loads((EXAMPLES / "trusted-managed-lab.json").read_text())
        self.assertEqual(set(preset), {"$schema", "agent"})
        agent = preset["agent"]["kodi-managed-lab"]
        self.assertNotIn("model", agent)
        rules = agent["permission"]
        self.assertEqual(rules["*"], "deny")
        self.assertEqual(rules["external_directory"], "deny")
        self.assertEqual(rules["bash"], "ask")
        discovered = {tool.removeprefix("kodi_lab_dev_") for tool, effect in rules.items()
                      if tool.startswith("kodi_lab_dev_") and effect == "allow"}
        self.assertTrue({"managed_credential_list", "managed_credential_apply"} <= discovered)
        public_test = {
            "managed_public_repository_status",
            "managed_public_repository_select",
            "managed_public_catalog",
            "managed_public_install",
        }
        self.assertEqual(documented - discovered, public_test)
        self.assertLessEqual(discovered, documented)
        self.assertTrue(all(rules.get("kodi_lab_dev_" + tool, rules["*"]) == "deny"
                            for tool in public_test))
        self.assertFalse(any(name.startswith(("kodi_lab_external_", "kodi_lab_production_"))
                             for name in rules))

    def test_optional_workflow_discovers_generic_operator_approvals(self):
        workflow = (REF / "managed-agent-workflow.md").read_text()
        for field in ("tools/list", "contract_version: 2", "approvals", "approval_digest"):
            self.assertIn(field, workflow)
        self.assertIn("host operator reviews,", workflow)
        self.assertIn("install only those private ZIPs", workflow)
        self.assertIn("Use passive inspection", workflow)
        self.assertIn("legacy single-approval response requires a Lab upgrade", workflow)

    def test_no_tracked_personal_repository_reference(self):
        names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0")
        forbidden = (
            b"-".join((b"kcook", b"lab", b"repo")),
            b".".join((b"repository", b"ai", b"kodi")),
        )
        matches = []
        for name in filter(None, names):
            path = ROOT / name.decode()
            data = path.read_bytes().lower()
            if any(value in data for value in forbidden):
                matches.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(matches, [])

    def test_default_workflow_uses_current_install_and_source_operations(self):
        workflow = (REF / "managed-agent-workflow.md").read_text()
        for name in ("managed_acquire", "managed_release", "managed-package-import",
                     "managed_addon_install", "managed_workspace_deploy",
                     "managed_snapshot_save", "managed_snapshot_load"):
            self.assertIn(name, workflow)
        self.assertIn("exact compatible runtime image", workflow)
        self.assertIn("verified package, dependency results and enablement", workflow)
        self.assertIn("Confirm execution separately", workflow)
        self.assertIn("one", workflow.lower())
        self.assertNotIn("workspace_deploy_preflight", workflow)
