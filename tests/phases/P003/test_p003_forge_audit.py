#!/usr/bin/env python3
"""Executable verification suite for P003 (A1, A2, A3)."""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
AUDIT_MD = ROOT / "docs/product/P003-FORGE-AUDIT-REPORT.md"
AUDIT_JSON = ROOT / "docs/product/P003-FORGE-AUDIT.json"
CONTRACT = BRAIN / ".contracts/P003-CLEAN-ROOM-BASELINE.json"
ADR = BRAIN / ".decisions/ADR-0003-P003-CLEAN-ROOM-REUSE-DECISION.md"
REQUIRED = [
    AUDIT_MD,
    AUDIT_JSON,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P003/P003-W1.md",
    BRAIN / ".worker/P003/P003-W2.md",
    BRAIN / ".worker/P003/P003-W3.md",
    BRAIN / ".worker/P003/P003-W4.md",
    BRAIN / ".finalizer/P003/INTEGRATION.md",
]
SECRET_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def validate_audit(audit: dict, contract: dict) -> list[str]:
    errors = []
    if audit.get("source_availability") == "UNAVAILABLE_IN_AUTHORIZED_SCOPE":
        if audit.get("reuse_decision") != "CLEAN_ROOM_BUILD":
            errors.append("unavailable source must select CLEAN_ROOM_BUILD")
        if audit.get("imported_forge_files"):
            errors.append("cannot import Forge files when source unavailable")
        if audit.get("inherited_dependencies"):
            errors.append("cannot inherit Forge dependencies when source unavailable")
        if audit.get("license_status") != "UNKNOWN_NO_SOURCE_TO_INSPECT":
            errors.append("license_status must honestly mark UNKNOWN_NO_SOURCE_TO_INSPECT")
    fb = audit.get("clean_room_fallback", {})
    if fb.get("enabled") is not True or fb.get("requires_forge_source") is not False:
        errors.append("clean_room_fallback must be enabled without requiring Forge")
    if fb.get("reentry_requires_adr_amendment") is not True:
        errors.append("reentry_requires_adr_amendment must be true")
    if fb.get("reentry_requires_secret_and_license_scan") is not True:
        errors.append("reentry_requires_secret_and_license_scan must be true")
    if not audit.get("authorized_sources_checked"):
        errors.append("authorized_sources_checked must be non-empty")
    if not audit.get("uninspected_scopes"):
        errors.append("uninspected_scopes must honestly record uninspected scopes")
    if contract.get("invariants", {}).get("unaudited_code_import_forbidden") is not True:
        errors.append("contract must forbid unaudited code imports")
    return errors


class TestP003DeliverablesA1(unittest.TestCase):
    def test_required_files_exist_lf_utf8(self):
        for p in REQUIRED:
            with self.subTest(path=str(p.relative_to(ROOT))):
                self.assertTrue(p.is_file())
                raw = p.read_bytes()
                self.assertGreater(len(raw), 40)
                self.assertNotIn(b"\r\n", raw)
                raw.decode("utf-8")

    def test_contract_and_adr_references(self):
        c = load_json(CONTRACT)
        self.assertEqual(c["source_phase"], "P003")
        self.assertTrue((ROOT / c["audit_artifact"]).is_file())
        self.assertTrue((ROOT / c["report_artifact"]).is_file())
        adr = ADR.read_text(encoding="utf-8")
        for s in ("## Context", "## Decision", "## Alternatives Considered", "## Consequences & Rollback"):
            self.assertIn(s, adr)


class TestP003CleanRoomA2(unittest.TestCase):
    def test_audit_invariants(self):
        errs = validate_audit(load_json(AUDIT_JSON), load_json(CONTRACT))
        self.assertEqual(errs, [], "\n".join(errs))

    def test_isolated_clean_room_smoke(self):
        """Prove clean-room workspace creation and Git/Python sanity work with zero Forge dependency."""
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            marker = t / "clean_room.txt"
            marker.write_text("ok\n", encoding="utf-8")
            self.assertEqual(marker.read_text(encoding="utf-8"), "ok\n")
            r = subprocess.run(["git", "init", "-b", "main"], cwd=t, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((t / ".git").is_dir())
        self.assertFalse((ROOT / "forge").exists())


class TestP003NegativeAndRegressionA3(unittest.TestCase):
    def setUp(self):
        self.audit = load_json(AUDIT_JSON)
        self.contract = load_json(CONTRACT)

    def test_rejects_importing_unaudited_forge_file(self):
        bad = copy.deepcopy(self.audit)
        bad["imported_forge_files"] = ["forge/main.py"]
        errs = validate_audit(bad, self.contract)
        self.assertTrue(any("import" in e for e in errs), errs)

    def test_rejects_fake_license_or_unscanned_reentry(self):
        bad = copy.deepcopy(self.audit)
        bad["license_status"] = "MIT"
        bad["clean_room_fallback"]["reentry_requires_secret_and_license_scan"] = False
        errs = validate_audit(bad, self.contract)
        self.assertTrue(any("license_status" in e for e in errs), errs)
        self.assertTrue(any("secret_and_license_scan" in e for e in errs), errs)

    def test_no_private_keys_or_user_paths(self):
        for p in REQUIRED:
            text = p.read_text(encoding="utf-8")
            self.assertIsNone(SECRET_RE.search(text))
            self.assertNotIn("C:\\Users\\", text)

    def test_brain_validate_regression(self):
        r = subprocess.run([sys.executable, ".brain/brain.py", "validate"], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("VALID: 156", r.stdout)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={result.testsRun} failures={len(result.failures)} errors={len(result.errors)} skipped={len(result.skipped)}")
    return 0 if (result.testsRun > 0 and not result.skipped and result.wasSuccessful()) else 1


if __name__ == "__main__":
    sys.exit(main())
