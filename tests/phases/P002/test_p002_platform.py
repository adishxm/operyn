#!/usr/bin/env python3
"""Executable verification suite for P002 (A1, A2, A3)."""
import copy
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
README = ROOT / "README.md"
PDR = ROOT / "docs/platform/P002-PLATFORM-DECISION-RECORD.md"
MATRIX = ROOT / "docs/platform/P002-CAPABILITY-AND-REQUIREMENTS-MATRIX.md"
BASELINE = ROOT / "docs/platform/P002-HARDWARE-BASELINE.json"
CONTRACT = BRAIN / ".contracts/P002-PLATFORM-BASELINE.json"
P001_CONTRACT = BRAIN / ".contracts/P001-PRODUCT-SCOPE.json"
ADR = BRAIN / ".decisions/ADR-0002-P002-PLATFORM-AND-HARDWARE-BASELINE.md"
PHASE_INDEX = BRAIN / "PHASE-INDEX.json"

SECRET_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\..*)?|credentials(?:\..*)?|secrets?(?:\..*)?|.*\.(?:pem|key|pfx|p12|jks|keystore|kdbx))$"
)
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
PII_KEY_RE = re.compile(r"(?i)(hostname|username|user_name|serial_number|mac_address|ip_address|password|api_key|token)")

REQUIRED_DELIVERABLES = [
    README,
    PDR,
    MATRIX,
    BASELINE,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P002/P002-W1.md",
    BRAIN / ".worker/P002/P002-W2.md",
    BRAIN / ".worker/P002/P002-W3.md",
    BRAIN / ".worker/P002/P002-W4.md",
    BRAIN / ".finalizer/P002/INTEGRATION.md",
]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def collect_keys(obj, out=None):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.append(str(k))
            collect_keys(v, out)
    elif isinstance(obj, list):
        for item in obj:
            collect_keys(item, out)
    return out


def validate_baseline(baseline: dict, contract: dict, p001_contract: dict, valid_phases: set[str]) -> list[str]:
    errors: list[str] = []
    if baseline.get("measurement_status") != "MEASURED_LOCAL_PROBE_SNAPSHOT":
        errors.append("measurement_status must be MEASURED_LOCAL_PROBE_SNAPSHOT")
    if baseline.get("pii_sanitized") is not True:
        errors.append("pii_sanitized must be true")

    for k in collect_keys(baseline):
        if PII_KEY_RE.search(k):
            errors.append(f"potential PII/secret key detected in baseline JSON: {k}")

    posture = baseline.get("platform_posture", {})
    if posture.get("cpu_only_path_supported") is not True:
        errors.append("cpu_only_path_supported must be true")
    if posture.get("mandatory_web_prototype") is not False:
        errors.append("mandatory_web_prototype must be false")
    if posture.get("desktop_first") is not True or posture.get("local_first") is not True:
        errors.append("desktop_first and local_first must be true")

    if p001_contract.get("invariants", {}).get("mandatory_separate_web_app") is not False:
        errors.append("P001 contract mismatch on mandatory_separate_web_app")
    if contract.get("invariants", {}).get("cpu_only_path_mandatory") is not True:
        errors.append("P002 contract must enforce cpu_only_path_mandatory")
    if contract.get("invariants", {}).get("mandatory_web_prototype") is not False:
        errors.append("P002 contract must enforce mandatory_web_prototype: false")

    hw = baseline.get("measured_hardware", {})
    for field in ("cpu_physical_cores", "cpu_logical_processors", "ram_physical_bytes", "system_disk_size_gb"):
        if not isinstance(hw.get(field), (int, float)) or hw[field] <= 0:
            errors.append(f"measured_hardware.{field} must be positive number")
    gpu = hw.get("discrete_gpu", {})
    if not isinstance(gpu.get("vram_total_mib"), int) or gpu["vram_total_mib"] <= 0:
        errors.append("discrete_gpu.vram_total_mib must be positive integer")

    reqs = baseline.get("requirements_draft", {})
    mn, bl, rc = reqs.get("minimum", {}), reqs.get("baseline", {}), reqs.get("recommended", {})
    for key in ("cpu_cores", "ram_gb", "free_disk_gb"):
        if not (mn.get(key, 0) <= bl.get(key, 0) <= rc.get(key, 0)):
            errors.append(f"requirements_draft.{key} must satisfy minimum <= baseline <= recommended")
    if mn.get("gpu_required") is not False or bl.get("gpu_required") is not False or rc.get("gpu_required") is not False:
        errors.append("gpu_required must remain false across minimum/baseline/recommended for CPU-only fallback")

    risk_ids = {r["id"] for r in baseline.get("identified_risks", []) if r.get("id")}
    for required_risk in ("DISK_HEADROOM_LOW", "FREE_RAM_SNAPSHOT_LOW", "WINDOWS_HOME_NO_BUILTIN_HYPERV"):
        if required_risk not in risk_ids:
            errors.append(f"missing measured risk {required_risk}")
    for r in baseline.get("identified_risks", []):
        if r.get("owner_phase") not in valid_phases:
            errors.append(f"risk {r.get('id')}: invalid owner_phase {r.get('owner_phase')!r}")

    unm_items = {u["item"] for u in baseline.get("unmeasured_items", []) if u.get("item")}
    for must_unm in ("sustained_cpu_gpu_thermals", "max_concurrent_sandboxes"):
        if must_unm not in unm_items:
            errors.append(f"unmeasured_items must explicitly defer {must_unm}")
    for u in baseline.get("unmeasured_items", []):
        if u.get("deferred_phase") not in valid_phases:
            errors.append(f"unmeasured {u.get('id')}: invalid deferred_phase {u.get('deferred_phase')!r}")

    return errors


class TestP002DeliverablesA1(unittest.TestCase):
    """P002-A1: Root README and all P002 deliverables exist, UTF-8 LF, and cross-reference."""

    def test_required_files_exist_nonempty_and_lf(self):
        for path in REQUIRED_DELIVERABLES:
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertTrue(path.is_file(), f"Missing deliverable: {path}")
                raw = path.read_bytes()
                self.assertGreater(len(raw), 50)
                self.assertNotIn(b"\r\n", raw, f"CRLF detected in {path}")
                raw.decode("utf-8")

    def test_readme_links_resolve(self):
        text = README.read_text(encoding="utf-8")
        self.assertIn("Aditya Kumar Sharma", text)
        self.assertIn("https://github.com/adishxm/operyn", text)
        links = re.findall(r"\[[^\]]+\]\(([^)#]+)\)", text)
        self.assertGreaterEqual(len(links), 10)
        for target in links:
            if target.startswith("http"):
                continue
            self.assertTrue((ROOT / target).exists(), f"Broken README link: {target}")

    def test_contract_and_adr_references_resolve(self):
        contract = load_json(CONTRACT)
        self.assertEqual(contract["source_phase"], "P002")
        self.assertFalse(contract["secrets_or_pii_allowed"])
        for key in ("baseline_artifact", "decision_record_artifact", "capability_matrix_artifact"):
            self.assertTrue((ROOT / contract[key]).is_file(), f"Missing contract ref: {contract[key]}")
        adr_text = ADR.read_text(encoding="utf-8")
        for section in ("## Context", "## Decision", "## Alternatives Considered", "## Consequences & Rollback"):
            self.assertIn(section, adr_text)


class TestP002HardwareAndPlatformA2(unittest.TestCase):
    """P002-A2: Measured hardware facts, CPU-only fallback, no mandatory web prototype."""

    def setUp(self):
        self.baseline = load_json(BASELINE)
        self.contract = load_json(CONTRACT)
        self.p001_contract = load_json(P001_CONTRACT)
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}

    def test_baseline_schema_invariants_and_risks(self):
        errors = validate_baseline(self.baseline, self.contract, self.p001_contract, self.valid_phases)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_live_host_sanity_matches_platform_class(self):
        self.assertEqual(platform.system(), "Windows")
        self.assertGreaterEqual(os.cpu_count() or 0, 1)
        total, _used, free = shutil.disk_usage(ROOT)
        self.assertGreater(total, 0)
        self.assertGreaterEqual(free, 0)
        hw = self.baseline["measured_hardware"]
        self.assertEqual(hw["cpu_logical_processors"], os.cpu_count())

    def test_docs_explicitly_cover_home_edition_cpu_only_and_no_web_prototype(self):
        pdr_text = PDR.read_text(encoding="utf-8")
        matrix_text = MATRIX.read_text(encoding="utf-8")
        for token in ("Home Single Language", "CPU-only", "No mandatory web prototype", "6141 MiB", "WSL", "Docker", "git revert"):
            self.assertIn(token, pdr_text, f"Missing {token!r} in PDR")
        for token in ("CPU-Only Path", "**YES** (mandatory)", "**NO (excluded)**", "Home"):
            self.assertIn(token, matrix_text, f"Missing {token!r} in capability matrix")


class TestP002NegativeAndHygieneA3(unittest.TestCase):
    """P002-A3: Negative/adversarial mutation checks, PII/secret hygiene, and validate regression."""

    def setUp(self):
        self.baseline = load_json(BASELINE)
        self.contract = load_json(CONTRACT)
        self.p001_contract = load_json(P001_CONTRACT)
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}

    def test_validator_rejects_dropping_cpu_only_or_forcing_web_prototype(self):
        bad = copy.deepcopy(self.baseline)
        bad["platform_posture"]["cpu_only_path_supported"] = False
        bad["platform_posture"]["mandatory_web_prototype"] = True
        errors = validate_baseline(bad, self.contract, self.p001_contract, self.valid_phases)
        self.assertTrue(any("cpu_only_path_supported" in e for e in errors), errors)
        self.assertTrue(any("mandatory_web_prototype" in e for e in errors), errors)

    def test_validator_rejects_unverified_sandbox_claim_and_bad_tier_order(self):
        bad = copy.deepcopy(self.baseline)
        bad["unmeasured_items"] = [u for u in bad["unmeasured_items"] if u["item"] != "max_concurrent_sandboxes"]
        bad["requirements_draft"]["minimum"]["ram_gb"] = 64
        bad["requirements_draft"]["minimum"]["gpu_required"] = True
        errors = validate_baseline(bad, self.contract, self.p001_contract, self.valid_phases)
        self.assertTrue(any("max_concurrent_sandboxes" in e for e in errors), errors)
        self.assertTrue(any("ram_gb" in e for e in errors), errors)
        self.assertTrue(any("gpu_required" in e for e in errors), errors)

    def test_validator_rejects_pii_key_and_unknown_phase(self):
        bad = copy.deepcopy(self.baseline)
        bad["measured_hardware"]["hostname"] = "sensitive-host"
        bad["identified_risks"][0]["owner_phase"] = "P999"
        errors = validate_baseline(bad, self.contract, self.p001_contract, self.valid_phases)
        self.assertTrue(any("hostname" in e for e in errors), errors)
        self.assertTrue(any("P999" in e for e in errors), errors)

    def test_no_secret_files_or_private_keys_or_user_paths_in_deliverables(self):
        proc = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        for rel in proc.stdout.splitlines():
            self.assertIsNone(SECRET_FILE_RE.search(rel), f"Secret-like filename exposed: {rel}")
        for path in REQUIRED_DELIVERABLES:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(PRIVATE_KEY_RE.search(text), f"Private key block in {path}")
            self.assertNotIn("C:\\Users\\", text, f"Local user path leaked in {path}")

    def test_brain_controller_validate_regression(self):
        proc = subprocess.run(
            [sys.executable, ".brain/brain.py", "validate"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            shell=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("VALID: 156", proc.stdout)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print(
        f"SUMMARY: testsRun={result.testsRun} failures={len(result.failures)} "
        f"errors={len(result.errors)} skipped={len(result.skipped)}"
    )
    if result.testsRun == 0 or result.skipped or not result.wasSuccessful():
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
